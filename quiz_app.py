"""Quiz exam window: questions on the left, live attention monitor on the right."""
import threading
import tkinter as tk
from tkinter import messagebox
from datetime import datetime

import cv2
from PIL import Image, ImageTk

from attension_sensor import AttentionMonitor, save_exam_record, format_time
from email_sender import send_result_email
from quiz_bank import build_exam, quiz_label, pass_mark, has_passed
import ui_theme as ui
from ui_theme import BG, CARD, TEXT, MUTED, PRIMARY, GREEN, RED, SIDEBAR, FONT, BORDER, PRIMARY_LIGHT

PREVIEW_W, PREVIEW_H = 280, 210


def run_quiz_exam(username, email, quiz_name, country=None):
    """Opens the quiz with the attention monitor. Returns the result dict, or None if not started."""
    quiz_type = quiz_label(quiz_name, country)  # e.g. "General Knowledge (Japan)"
    questions = build_exam(username, quiz_name, country)  # new questions for this student
    if not questions:
        messagebox.showerror("Quiz", f"No questions found for '{quiz_type}'.")
        return None

    monitor = AttentionMonitor()
    if not monitor.camera_ok:
        monitor.stop()
        messagebox.showerror("Camera", "Camera not detected.\nThe exam needs a working webcam.")
        return None

    win = ui.make_window(f"{quiz_type} Quiz - Attention Monitor", 1100, 660, resizable=True)
    win.minsize(960, 600)

    state = {"index": 0, "finished": False, "result": None}
    chosen = [None] * len(questions)  # index of the chosen option per question
    exam_start = datetime.now()

    # ================= TOP BAR =================
    top = tk.Frame(win, bg=SIDEBAR)
    top.pack(fill="x")
    tk.Label(top, text="\U0001F441", bg=SIDEBAR, fg="white", font=(FONT, 15)).pack(side="left", padx=(18, 6), pady=12)
    tk.Label(top, text=f"{quiz_type} Quiz", bg=SIDEBAR, fg="white",
             font=(FONT, 14, "bold")).pack(side="left")
    timer_lbl = tk.Label(top, text="\u23F1 00:00", bg="#1e293b", fg="white",
                         font=(FONT, 11, "bold"), padx=12, pady=4)
    timer_lbl.pack(side="right", padx=18)
    tk.Label(top, text=f"\U0001F464  {username}", bg=SIDEBAR, fg=ui.SIDEBAR_MUTED,
             font=(FONT, 10)).pack(side="right", padx=6)

    body = tk.Frame(win, bg=BG)
    body.pack(fill="both", expand=True)

    # ================= SIDEBAR: CAMERA + STATS =================
    side = tk.Frame(body, bg=SIDEBAR, width=PREVIEW_W + 40)
    side.pack(side="right", fill="y")
    side.pack_propagate(False)

    tk.Label(side, text="ATTENTION MONITOR", bg=SIDEBAR, fg="#9ca3af",
             font=(FONT, 9, "bold")).pack(pady=(18, 8))
    preview = tk.Label(side, bg="black", width=PREVIEW_W, height=PREVIEW_H)
    preview.pack(padx=20)

    status_lbl = tk.Label(side, text="FOCUSED", bg=GREEN, fg="white",
                          font=(FONT, 11, "bold"), pady=6)
    status_lbl.pack(fill="x", padx=20, pady=(10, 14))

    stats = tk.Frame(side, bg=SIDEBAR)
    stats.pack(fill="x", padx=20)
    stats.columnconfigure((0, 1), weight=1)
    tk.Label(stats, text="DISTRACTIONS", bg=SIDEBAR, fg="#9ca3af",
             font=(FONT, 8, "bold")).grid(row=0, column=0, sticky="w")
    tk.Label(stats, text="DISTRACTED TIME", bg=SIDEBAR, fg="#9ca3af",
             font=(FONT, 8, "bold")).grid(row=0, column=1, sticky="w")
    count_lbl = tk.Label(stats, text="0", bg=SIDEBAR, fg="white", font=(FONT, 22, "bold"))
    count_lbl.grid(row=1, column=0, sticky="w")
    dtime_lbl = tk.Label(stats, text="00:00", bg=SIDEBAR, fg="white", font=(FONT, 22, "bold"))
    dtime_lbl.grid(row=1, column=1, sticky="w")

    tk.Label(side, text="Keep your face in view and\nlook at the screen.",
             bg=SIDEBAR, fg="#6b7280", font=(FONT, 9), justify="center").pack(side="bottom", pady=16)

    # ================= MAIN: QUESTION AREA =================
    main = tk.Frame(body, bg=BG)
    main.pack(side="left", fill="both", expand=True, padx=24, pady=18)

    # Question number buttons (blue = answered, outlined = current)
    nav = tk.Frame(main, bg=BG)
    nav.pack(fill="x", pady=(0, 12))
    nav_btns = []
    per_row = 13  # wrap onto more rows for long quizzes
    for i in range(len(questions)):
        b = tk.Button(nav, text=str(i + 1), width=3, relief="flat", bd=0, font=(FONT, 9, "bold"),
                      cursor="hand2", pady=3, command=lambda i=i: show_question(i))
        b.grid(row=i // per_row, column=i % per_row, padx=2, pady=2)
        nav_btns.append(b)

    bar_bg = tk.Frame(main, bg=BORDER, height=6)
    bar_bg.pack(fill="x", pady=(0, 14))
    bar_fill = tk.Frame(bar_bg, bg=GREEN, height=6)
    bar_fill.place(x=0, y=0, relheight=1, relwidth=0)

    card = tk.Frame(main, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
    card.pack(fill="both", expand=True)

    progress_lbl = tk.Label(card, text="", bg=CARD, fg=PRIMARY, font=(FONT, 9, "bold"))
    progress_lbl.pack(anchor="w", padx=28, pady=(24, 6))
    question_lbl = tk.Label(card, text="", bg=CARD, fg=TEXT, font=(FONT, 16, "bold"),
                            wraplength=600, justify="left")
    question_lbl.pack(anchor="w", padx=28, pady=(0, 18))

    # Answer options: clickable cards (blue when selected)
    option_btns = []
    for i in range(4):
        opt = tk.Frame(card, bg=CARD, highlightthickness=1, highlightbackground=BORDER, cursor="hand2")
        letter = tk.Label(opt, text=chr(65 + i), width=3, bg="#f1f3f7", fg=MUTED,
                          font=(FONT, 11, "bold"), pady=8)
        letter.pack(side="left", fill="y")
        txt = tk.Label(opt, text="", bg=CARD, fg=TEXT, font=(FONT, 12), anchor="w", padx=14)
        txt.pack(side="left", fill="both", expand=True)
        opt.pack(fill="x", padx=28, pady=5)
        for w in (opt, letter, txt):
            w.bind("<Button-1>", lambda e, i=i: on_choose(i))
            w.bind("<Enter>", lambda e, i=i: paint_option(i, hover=True))
            w.bind("<Leave>", lambda e, i=i: paint_option(i))
        option_btns.append((opt, letter, txt))

    buttons = tk.Frame(main, bg=BG)
    buttons.pack(fill="x", pady=(14, 0))
    prev_btn = ui.button(buttons, "\u2190  Previous", lambda: show_question(state["index"] - 1),
                         kind="secondary", width=12)
    prev_btn.pack(side="left")
    submit_btn = ui.button(buttons, "\u2714  Submit Exam", lambda: submit(), kind="success", width=14)
    submit_btn.pack(side="right")
    next_btn = ui.button(buttons, "Next  \u2192", lambda: show_question(state["index"] + 1), width=12)
    next_btn.pack(side="right", padx=8)

    # ---------- question logic ----------
    def refresh_nav():
        for i, b in enumerate(nav_btns):
            answered = chosen[i] is not None
            current = i == state["index"]
            b.config(bg=PRIMARY if answered else "#e5e7eb",
                     fg="white" if answered else TEXT,
                     highlightthickness=2,
                     highlightbackground=SIDEBAR if current else BG)
        done = sum(c is not None for c in chosen)
        bar_fill.place(relwidth=done / len(questions))

    def paint_option(j, hover=False):
        opt, letter, txt = option_btns[j]
        selected = chosen[state["index"]] == j
        if selected:
            opt.config(highlightbackground=PRIMARY, highlightthickness=2)
            letter.config(bg=PRIMARY, fg="white")
            txt.config(bg=PRIMARY_LIGHT)
        else:
            opt.config(highlightbackground=PRIMARY if hover else BORDER, highlightthickness=1)
            letter.config(bg="#f1f3f7", fg=MUTED)
            txt.config(bg="#f8faff" if hover else CARD)

    def show_question(i):
        if not 0 <= i < len(questions):
            return
        state["index"] = i
        q = questions[i]
        progress_lbl.config(text=f"QUESTION {i + 1} OF {len(questions)}")
        question_lbl.config(text=q["question"])
        for j, (opt, letter, txt) in enumerate(option_btns):
            if j < len(q["options"]):
                txt.config(text=q["options"][j])
                opt.pack(fill="x", padx=28, pady=5)
                paint_option(j)
            else:
                opt.pack_forget()
        prev_btn.config(state="normal" if i > 0 else "disabled")
        next_btn.config(state="normal" if i < len(questions) - 1 else "disabled")
        refresh_nav()

    def on_choose(j):
        chosen[state["index"]] = j
        for k in range(len(option_btns)):
            paint_option(k)
        refresh_nav()

    # ---------- live camera + stats (polled from the monitor thread) ----------
    def update_monitor():
        if state["finished"]:
            return
        frame = monitor.get_frame()
        if frame is not None:
            img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)).resize((PREVIEW_W, PREVIEW_H))
            photo = ImageTk.PhotoImage(img)
            preview.config(image=photo, width=PREVIEW_W, height=PREVIEW_H)
            preview.image = photo  # keep a reference

        active = monitor.distraction_active
        if monitor.camera_lost:
            status_lbl.config(text="CAMERA LOST", bg=RED)
        elif monitor.multiple_faces:
            status_lbl.config(text="⚠ ANOTHER PERSON", bg=RED)
        else:
            status_lbl.config(text="DISTRACTED" if active else "FOCUSED", bg=RED if active else GREEN)
        count_lbl.config(text=str(monitor.distraction_count), fg="#fca5a5" if active else "white")
        dtime_lbl.config(text=format_time(monitor.live_distracted_time()),
                         fg="#fca5a5" if active else "white")
        timer_lbl.config(text="\u23F1 " + format_time((datetime.now() - exam_start).total_seconds()))
        win.after(60, update_monitor)

    # ---------- finishing ----------
    def submit(ended_by="Submitted"):
        if state["finished"]:
            return
        unanswered = chosen.count(None)
        if ended_by == "Submitted":
            msg = "Submit your exam now?"
            if unanswered:
                msg = f"You have {unanswered} unanswered question(s).\n\nSubmit anyway?"
            if not messagebox.askyesno("Submit Exam", msg, parent=win):
                return
        finish(ended_by)

    def on_close():
        if state["finished"]:
            win.destroy()
            return
        if messagebox.askyesno("Leave Exam",
                               "Closing will submit your exam with the answers given so far.\n\n"
                               "Submit and close?", parent=win):
            finish("Closed early")

    def finish(ended_by):
        state["finished"] = True
        monitor.stop()
        exam_end = datetime.now()

        answers = []
        score = 0
        for q, c in zip(questions, chosen):
            correct = c == q["answer"]
            score += correct
            answers.append({
                "question": q["question"],
                "your_answer": q["options"][c] if c is not None else "(not answered)",
                "correct_answer": q["options"][q["answer"]],
                "correct": correct,
            })

        result = {
            "username": username,
            "quiz_type": quiz_type,
            "score": score,
            "total": len(questions),
            "passed": has_passed(score, len(questions)),
            "answers": answers,
            "start": exam_start,
            "end": exam_end,
            "duration_secs": int((exam_end - exam_start).total_seconds()),
            "distractions": monitor.distraction_count,
            "distracted_secs": round(monitor.total_distracted_time, 1),
            "ended_by": ended_by,
        }
        save_exam_record(result)
        state["result"] = result
        show_result(result)

    def show_result(result):
        for w in body.winfo_children():
            w.destroy()

        passed = result["passed"]
        accent = GREEN if passed else RED
        box = tk.Frame(body, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        box.place(relx=0.5, rely=0.5, anchor="center", width=580, height=500)
        tk.Frame(box, bg=accent, height=5).pack(fill="x")

        tk.Label(box, text="\U0001F389  Congratulations, you passed!" if passed else "Exam Submitted",
                 bg=CARD, fg=TEXT, font=(FONT, 18, "bold")).pack(pady=(24, 4))
        tk.Label(box, text=f"{quiz_type} Quiz  •  {username}", bg=CARD, fg=MUTED,
                 font=(FONT, 10)).pack()

        tk.Label(box, text=f"{result['score']} / {result['total']}", bg=CARD,
                 fg=accent, font=(FONT, 40, "bold")).pack(pady=(14, 0))
        tk.Label(box, text="PASSED" if passed else "NOT PASSED", bg=accent, fg="white",
                 font=(FONT, 10, "bold"), padx=14, pady=3).pack(pady=(2, 4))
        tk.Label(box, text=f"Pass mark: {pass_mark(result['total'])} / {result['total']}",
                 bg=CARD, fg=MUTED, font=(FONT, 9)).pack()

        row = tk.Frame(box, bg=CARD)
        row.pack(pady=18)
        for label, value in [("DISTRACTIONS", str(result["distractions"])),
                             ("DISTRACTED TIME", format_time(result["distracted_secs"])),
                             ("EXAM TIME", format_time(result["duration_secs"]))]:
            cell = tk.Frame(row, bg=CARD)
            cell.pack(side="left", padx=18)
            tk.Label(cell, text=value, bg=CARD, fg=TEXT, font=(FONT, 16, "bold")).pack()
            tk.Label(cell, text=label, bg=CARD, fg=MUTED, font=(FONT, 8, "bold")).pack()

        what = "certificate" if passed else "result"
        email_lbl = tk.Label(box, text=f"Sending your {what} to {email or 'your email'}...",
                             bg=CARD, fg=MUTED, font=(FONT, 10), wraplength=460)
        email_lbl.pack(pady=(4, 10))
        ui.button(box, "Close", win.destroy, width=14).pack()

        # Send the email in the background so the window stays responsive
        outcome = {}

        def send():
            outcome["value"] = send_result_email(email, result)

        def check_sent():
            if "value" not in outcome:
                win.after(200, check_sent)
                return
            ok, info = outcome["value"]
            email_lbl.config(text=("✔ " if ok else "✖ ") + info, fg=GREEN if ok else RED)

        threading.Thread(target=send, daemon=True).start()
        check_sent()

    win.protocol("WM_DELETE_WINDOW", on_close)
    show_question(0)
    monitor.start()
    update_monitor()
    win.mainloop()

    monitor.stop()  # in case the window was destroyed some other way
    return state["result"]
