import cv2
import mediapipe as mp
import numpy as np
import time
import threading
import winsound
import sys
import os
import csv
import json
from datetime import datetime


# ---------------- PATHS ----------------
def app_dir():
    # Folder next to the .exe when built, or next to this script when run from source
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


# ---------------- EXAM RECORDS ----------------
RECORDS_FILE = os.path.join(app_dir(), "exam_records.csv")
MAX_DISTRACTIONS = 10  # standalone monitor ends when this many distractions are reached
TIME_FMT = "%Y-%m-%d %H:%M:%S"

# "Answers" holds the per-question details as JSON; it is not shown in the admin table
RECORD_HEADER = ["Username", "Quiz Type", "Score", "Result", "Start Time", "End Time",
                 "Exam Duration (sec)", "Distractions", "Distracted Time (sec)",
                 "Ended By", "Answers"]
DISPLAY_HEADER = RECORD_HEADER[:-1]


def load_records():
    if not os.path.exists(RECORDS_FILE):
        return []
    with open(RECORDS_FILE, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    # Older files have fewer columns: fill the missing ones with "-"
    return [{col: (r.get(col) or ("" if col == "Answers" else "-")) for col in RECORD_HEADER}
            for r in rows]


def save_records(records):
    with open(RECORDS_FILE, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=RECORD_HEADER)
        writer.writeheader()
        writer.writerows(records)


def save_exam_record(result):
    """Appends one finished exam (the result dict) to exam_records.csv."""
    records = load_records()  # also upgrades an old-format file to the new columns
    records.append({
        "Username": result["username"],
        "Quiz Type": result.get("quiz_type", "-"),
        "Score": f"{result['score']}/{result['total']}" if result.get("total") else "-",
        "Result": ("Passed" if result.get("passed") else "Not passed") if result.get("total") else "-",
        "Start Time": result["start"].strftime(TIME_FMT),
        "End Time": result["end"].strftime(TIME_FMT),
        "Exam Duration (sec)": result["duration_secs"],
        "Distractions": result["distractions"],
        "Distracted Time (sec)": result["distracted_secs"],
        "Ended By": result["ended_by"],
        "Answers": json.dumps(result.get("answers", [])),
    })
    save_records(records)


# ---------------- ATTENTION MONITOR ----------------
class AttentionMonitor:
    """Reads the webcam, detects distractions and keeps the totals.

    Use step() for one frame at a time, or start() to run it in a background thread.
    """

    # Detection rules (same values as before)
    EAR_THRESHOLD = 0.26
    EYE_DISTRACT_TIME = 2
    HEAD_SENSITIVITY = 0.06
    HEAD_CONFIRM_TIME = 0.3
    FACE_MISSING_TIME = 1
    EXTRA_FACE_TIME = 0.5    # another person must be visible this long to count
    MAX_FACES = 3            # how many faces MediaPipe looks for

    LEFT_EYE = [33, 160, 158, 133, 153, 144]
    RIGHT_EYE = [362, 385, 387, 263, 373, 380]
    NOSE_TIP = 1
    LEFT_CHEEK = 234
    RIGHT_CHEEK = 454

    def __init__(self, camera_index=0):
        self.cap = cv2.VideoCapture(camera_index)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        self.camera_ok = self.cap.isOpened()

        self.face_mesh = mp.solutions.face_mesh.FaceMesh(
            refine_landmarks=False, max_num_faces=self.MAX_FACES,
            min_detection_confidence=0.5, min_tracking_confidence=0.5)

        self.eye_closed_start = None
        self.head_violation_start = None
        self.face_missing_start = None
        self.extra_face_start = None
        self.multiple_faces = False   # True while another person is in view
        self.face_count = 0

        self.distraction_active = False
        self.distraction_start_time = None
        self.distraction_count = 0
        self.total_distracted_time = 0.0
        self.camera_lost = False

        self.latest_frame = None  # last camera frame (BGR), for previews
        self._lock = threading.Lock()
        self._running = False
        self._thread = None

    # ---------- helpers ----------
    @staticmethod
    def _ear(points, landmarks, w, h):
        c = [np.array((landmarks[p].x * w, landmarks[p].y * h)) for p in points]
        A = np.linalg.norm(c[1] - c[5])
        B = np.linalg.norm(c[2] - c[4])
        C = np.linalg.norm(c[0] - c[3])
        return (A + B) / (2.0 * C)

    def live_distracted_time(self):
        total = self.total_distracted_time
        if self.distraction_active:
            total += time.time() - self.distraction_start_time
        return total

    # ---------- one frame ----------
    def step(self):
        """Processes one camera frame. Returns False if the camera stopped."""
        ret, frame = self.cap.read()
        if not ret:
            self.camera_lost = True
            return False

        h, w, _ = frame.shape
        results = self.face_mesh.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        now = time.time()
        rule_broken = False

        faces = results.multi_face_landmarks or []
        self.face_count = len(faces)

        # EXTRA FACE RULE: someone else is in view
        if len(faces) > 1:
            if self.extra_face_start is None:
                self.extra_face_start = now
            elif now - self.extra_face_start >= self.EXTRA_FACE_TIME:
                rule_broken = True
                self.multiple_faces = True
        else:
            self.extra_face_start = None
            self.multiple_faces = False

        # FACE RULE
        if not faces:
            if self.face_missing_start is None:
                self.face_missing_start = now
            elif now - self.face_missing_start >= self.FACE_MISSING_TIME:
                rule_broken = True
        else:
            self.face_missing_start = None
            # The student is the largest (closest) face
            lm = max(faces, key=lambda f: abs(f.landmark[self.RIGHT_CHEEK].x
                                              - f.landmark[self.LEFT_CHEEK].x)).landmark

            # EYE RULE
            ear = (self._ear(self.LEFT_EYE, lm, w, h) + self._ear(self.RIGHT_EYE, lm, w, h)) / 2
            if ear < self.EAR_THRESHOLD:
                if self.eye_closed_start is None:
                    self.eye_closed_start = now
                elif now - self.eye_closed_start >= self.EYE_DISTRACT_TIME:
                    rule_broken = True
            else:
                self.eye_closed_start = None

            # HEAD RULE
            face_center = (lm[self.LEFT_CHEEK].x + lm[self.RIGHT_CHEEK].x) / 2
            if abs(lm[self.NOSE_TIP].x - face_center) > self.HEAD_SENSITIVITY:
                if self.head_violation_start is None:
                    self.head_violation_start = now
                elif now - self.head_violation_start >= self.HEAD_CONFIRM_TIME:
                    rule_broken = True
            else:
                self.head_violation_start = None

        # DISTRACTION
        if rule_broken:
            if not self.distraction_active:
                self.distraction_active = True
                self.distraction_start_time = now
                self.distraction_count += 1
                winsound.MessageBeep(winsound.MB_ICONHAND)
        elif self.distraction_active:
            self.distraction_active = False
            self.total_distracted_time += now - self.distraction_start_time

        with self._lock:
            self.latest_frame = frame
        return True

    def get_frame(self):
        with self._lock:
            return None if self.latest_frame is None else self.latest_frame.copy()

    # ---------- background thread ----------
    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self):
        while self._running:
            if not self.step():
                break

    def stop(self):
        """Stops the camera and closes an open distraction. Safe to call more than once."""
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None
        if self.distraction_active:
            self.total_distracted_time += time.time() - self.distraction_start_time
            self.distraction_active = False
        if self.cap is not None:
            self.cap.release()
            self.cap = None
            self.face_mesh.close()


# ---------------- STANDALONE MONITOR (camera window only, no quiz) ----------------
FONT = cv2.FONT_HERSHEY_SIMPLEX


def format_time(seconds):
    seconds = int(seconds)
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def draw_info_panel(frame, count, distracted_secs, active):
    # Two-column card: DISTRACTIONS | DISTRACTED TIME
    x, y, w, h = 12, 12, 300, 78
    overlay = frame.copy()
    cv2.rectangle(overlay, (x, y), (x + w, y + h), (20, 20, 20), -1)
    cv2.addWeighted(overlay, 0.7, frame, 0.3, 0, frame)

    accent = (60, 60, 230) if active else (90, 200, 90)
    cv2.rectangle(frame, (x, y), (x + 5, y + h), accent, -1)

    label_color = (170, 170, 170)
    value_color = (60, 60, 240) if active else (255, 255, 255)
    mid = x + w // 2
    cv2.line(frame, (mid, y + 14), (mid, y + h - 14), (80, 80, 80), 1, cv2.LINE_AA)

    cv2.putText(frame, "DISTRACTIONS", (x + 20, y + 26), FONT, 0.45, label_color, 1, cv2.LINE_AA)
    cv2.putText(frame, str(count), (x + 20, y + 64), FONT, 1.1, value_color, 2, cv2.LINE_AA)
    cv2.putText(frame, "DISTRACTED TIME", (mid + 14, y + 26), FONT, 0.45, label_color, 1, cv2.LINE_AA)
    cv2.putText(frame, format_time(distracted_secs), (mid + 14, y + 64),
                FONT, 1.1, value_color, 2, cv2.LINE_AA)


def run_attension_sensor(logged_user="User", wait_for_enter=True):
    """Camera-only monitor (for testing). Returns a result dict, or None if no camera."""
    monitor = AttentionMonitor()
    if not monitor.camera_ok:
        print("Camera not detected")
        monitor.stop()
        if wait_for_enter:
            input("Press Enter to exit...")
        return None

    exam_start = datetime.now()
    ended_by = "Pressed Q"

    while True:
        if not monitor.step():
            ended_by = "Camera lost"
            break
        if monitor.distraction_count >= MAX_DISTRACTIONS:
            ended_by = f"{MAX_DISTRACTIONS} distractions"
            break

        frame = monitor.get_frame()
        draw_info_panel(frame, monitor.distraction_count,
                        monitor.live_distracted_time(), monitor.distraction_active)
        if monitor.multiple_faces:
            cv2.putText(frame, "ANOTHER PERSON DETECTED", (12, 120),
                        FONT, 0.7, (60, 60, 240), 2, cv2.LINE_AA)
        cv2.imshow("Strict Attention Monitor", frame)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    monitor.stop()
    cv2.destroyAllWindows()

    exam_end = datetime.now()
    result = {
        "username": logged_user,
        "quiz_type": "-",
        "start": exam_start,
        "end": exam_end,
        "duration_secs": int((exam_end - exam_start).total_seconds()),
        "distractions": monitor.distraction_count,
        "distracted_secs": round(monitor.total_distracted_time, 1),
        "ended_by": ended_by,
    }
    save_exam_record(result)

    print("Session Ended")
    print("Student:", logged_user)
    print("Total Distractions:", result["distractions"])
    print("Total Distracted Time:", result["distracted_secs"], "sec")
    if wait_for_enter:
        input("Press Enter to exit...")
    return result


# ---------------- RUN ----------------
if __name__ == "__main__":
    # Username can be passed on the command line: python attension_sensor.py <username>
    user = sys.argv[1] if len(sys.argv) > 1 else "TestUser"
    run_attension_sensor(user)
