import tkinter as tk
from tkinter import messagebox, ttk
import json
import os
import re
import secrets
import shutil
import sys
import threading

from datetime import datetime, timedelta

from attension_sensor import (app_dir, load_records, save_records,
                              DISPLAY_HEADER, TIME_FMT)
from email_sender import (send_result_email, send_reset_code_email,
                          send_password_changed_email)
from quiz_app import run_quiz_exam
from quiz_bank import (load_quizzes, countries_for, exam_size, quiz_label,
                       pass_mark, has_passed)
import ui_theme as ui

# Quiz chosen on the first screen; used when a student logs in or registers
SELECTED_QUIZ = None
SELECTED_COUNTRY = None   # chosen for quizzes with country banks (General Knowledge)
LOGGED_IN_STUDENT = None  # (username, email) when a student logged in before picking a quiz

# ---------------- DATA FILE LOCATION ----------------
# users.json lives next to the script / .exe so new accounts are saved permanently.
USERS_FILE = os.path.join(app_dir(), "users.json")

# First run: create users.json from the bundled copy (built .exe) or from users.example.json
if not os.path.exists(USERS_FILE):
    candidates = [os.path.join(app_dir(), "users.example.json")]
    if hasattr(sys, "_MEIPASS"):
        candidates.insert(0, os.path.join(sys._MEIPASS, "users.json"))
    for start_file in candidates:
        if os.path.exists(start_file):
            shutil.copy(start_file, USERS_FILE)
            break

QUIZ_ICONS = {"General Knowledge": "\U0001F30D", "Python": "\U0001F40D", "Maths": "➗",
              "Automotive": "\U0001F697"}


# ---------------- USER DATA HELPERS ----------------
def load_users():
    if not os.path.exists(USERS_FILE):
        return {}
    with open(USERS_FILE, "r") as f:
        return json.load(f)


def save_users(users):
    with open(USERS_FILE, "w") as f:
        json.dump(users, f, indent=4)


def error_label(parent):
    """Red message line used for form errors (hidden while empty)."""
    lbl = tk.Label(parent, text="", bg=ui.CARD, fg=ui.RED, font=ui.font(9, "bold"),
                   wraplength=320, justify="left")
    lbl.pack(anchor="w", pady=(0, 8))
    return lbl


# ---------------- QUIZ TYPE SELECTION (FIRST SCREEN) ----------------
def current_quiz():
    """Quiz name shown to the student, e.g. 'General Knowledge (Japan)'."""
    return quiz_label(SELECTED_QUIZ, SELECTED_COUNTRY)


def choice_card(parent, icon, title_text, sub_text, on_click):
    """A clickable card with an icon, a title and a subtitle (used for quizzes and countries)."""
    card = tk.Frame(parent, bg=ui.CARD, highlightthickness=1,
                    highlightbackground=ui.BORDER, cursor="hand2")
    card.pack(fill="x", pady=5)
    icon_lbl = tk.Label(card, text=icon, bg=ui.PRIMARY_LIGHT, fg=ui.PRIMARY,
                        font=ui.font(14, "bold"), width=4)
    icon_lbl.pack(side="left", fill="y", ipady=6)
    arrow = tk.Label(card, text="→", bg=ui.CARD, fg=ui.MUTED, font=ui.font(14, "bold"))
    arrow.pack(side="right", padx=14)  # packed before the text so it always has room
    text = tk.Frame(card, bg=ui.CARD)
    text.pack(side="left", padx=12, pady=8)
    title = tk.Label(text, text=title_text, bg=ui.CARD, fg=ui.TEXT, font=ui.font(11, "bold"))
    title.pack(anchor="w")
    sub = tk.Label(text, text=sub_text, bg=ui.CARD, fg=ui.MUTED, font=ui.font(9))
    sub.pack(anchor="w")

    parts = [card, text, title, sub, arrow]

    def hover(on):
        bg = ui.PRIMARY_LIGHT if on else ui.CARD
        for p in parts:
            p.config(bg=bg)
        card.config(highlightbackground=ui.PRIMARY if on else ui.BORDER)
        arrow.config(fg=ui.PRIMARY if on else ui.MUTED)

    for p in parts + [icon_lbl]:
        p.bind("<Enter>", lambda e: hover(True))
        p.bind("<Leave>", lambda e: hover(False))
        p.bind("<Button-1>", lambda e: on_click())
    return card


def after_quiz_chosen():
    """Quiz (and country) picked: start the exam if a student is already logged in, else log in."""
    if LOGGED_IN_STUDENT:
        start_exam(*LOGGED_IN_STUDENT)
    else:
        login()


def quiz_select():
    global SELECTED_QUIZ, SELECTED_COUNTRY
    SELECTED_QUIZ = SELECTED_COUNTRY = None
    quizzes = load_quizzes()
    win = ui.make_window("Attention Monitor - Choose Quiz", 820, 600)
    if LOGGED_IN_STUDENT:
        subtitle = (f"Logged in as {LOGGED_IN_STUDENT[0]}. Pick a quiz to start your exam. "
                    f"Your attention is monitored through the webcam.")
    else:
        subtitle = ("Pick a quiz to begin. Your attention is monitored through the "
                    "webcam while you answer.")
    form = ui.auth_layout(win, "Choose your quiz", subtitle)

    if not quizzes:
        tk.Label(form, text="No quizzes found in quizzes.json", bg=ui.CARD, fg=ui.RED,
                 font=ui.font(10, "bold")).pack(anchor="w")

    def choose(name):
        global SELECTED_QUIZ
        SELECTED_QUIZ = name
        win.destroy()
        if countries_for(name, quizzes):
            country_select()
        else:
            after_quiz_chosen()

    for name in quizzes:
        size = exam_size(name, quizzes)
        n_countries = len(countries_for(name, quizzes))
        if n_countries:
            sub = f"{size} questions  •  {n_countries} countries"
        else:
            sub = f"{size} questions  •  pass {pass_mark(size)}/{size}"
        choice_card(form, QUIZ_ICONS.get(name, "\U0001F4DD"), name, sub,
                    lambda n=name: choose(n))

    def open_login():
        win.destroy()
        login()

    def log_out():
        global LOGGED_IN_STUDENT
        LOGGED_IN_STUDENT = None
        win.destroy()
        quiz_select()

    row = tk.Frame(form, bg=ui.CARD)
    row.pack(fill="x", pady=(18, 0))
    if LOGGED_IN_STUDENT:
        tk.Label(row, text=f"Not {LOGGED_IN_STUDENT[0]}?", bg=ui.CARD, fg=ui.MUTED,
                 font=ui.font(9)).pack(side="left")
        ui.link(row, "Log out", log_out).pack(side="left", padx=4)
    else:
        tk.Label(row, text="Admin or returning student?", bg=ui.CARD, fg=ui.MUTED,
                 font=ui.font(9)).pack(side="left")
        ui.link(row, "Log in", open_login).pack(side="left", padx=4)

    win.mainloop()


# ---------------- COUNTRY SELECTION (General Knowledge) ----------------
COUNTRY_CODES = {"World": "\U0001F30D", "India": "IN", "Japan": "JP", "USA": "US", "UK": "UK",
                 "Australia": "AU"}


def country_select():
    quizzes = load_quizzes()
    countries = countries_for(SELECTED_QUIZ, quizzes)
    per_exam = exam_size(SELECTED_QUIZ, quizzes)

    win = ui.make_window("Attention Monitor - Choose Country", 820, 720)
    form = ui.auth_layout(win, "Choose a country",
                          f"All {per_exam} questions in your exam will be about the country "
                          f"you pick. Choose World for international questions.",
                          badge=f"Quiz: {SELECTED_QUIZ}")

    def choose(country):
        global SELECTED_COUNTRY
        SELECTED_COUNTRY = country
        win.destroy()
        after_quiz_chosen()

    for c in countries:
        n = len(quizzes[SELECTED_QUIZ]["countries"][c])
        sub = f"{n} international questions" if c == "World" else f"{n} questions"
        choice_card(form, COUNTRY_CODES.get(c, c[:2].upper()), c, sub,
                    lambda c=c: choose(c))

    def back():
        win.destroy()
        quiz_select()

    ui.link(form, "← Back to quiz selection", back, fg=ui.MUTED).pack(anchor="w", pady=(14, 0))
    win.mainloop()


# ---------------- START EXAM + EMAIL RESULT ----------------
def start_exam(username, email):
    # The quiz window monitors attention, saves the record and emails the result/certificate
    run_quiz_exam(username, email, SELECTED_QUIZ, SELECTED_COUNTRY)
    sys.exit(0)


# ---------------- REGISTER WINDOW ----------------
def register_window(parent):
    parent.destroy()

    reg = ui.make_window("Create Account - Attention Monitor", 820, 600)
    if SELECTED_QUIZ:
        form = ui.auth_layout(reg, "Create account",
                              f"Register to start the {current_quiz()} quiz.",
                              badge=f"Quiz: {current_quiz()}")
    else:
        form = ui.auth_layout(reg, "Create account",
                              "Register as a student. You will choose your quiz next.")

    user_entry = ui.field(form, "Username")
    email_entry = ui.field(form, "Email (your result is sent here)")
    pass_entry = ui.field(form, "Password", show="•")
    confirm_entry = ui.field(form, "Confirm password", show="•")
    err = error_label(form)

    def register_user():
        username = user_entry.get().strip()
        email = email_entry.get().strip()
        password = pass_entry.get().strip()

        if not username or not password or not email:
            err.config(text="All fields are required.")
            return
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", email):
            err.config(text="Please enter a valid email address.")
            return
        if password != confirm_entry.get().strip():
            err.config(text="Passwords do not match.")
            return

        users = load_users()
        if username in users:
            err.config(text="That username is already taken.")
            return
        if any(u.get("email", "").lower() == email.lower() for u in users.values()):
            err.config(text="That email is already registered.")
            return

        users[username] = {"password": password, "email": email}
        save_users(users)
        next_step = (f"Your {current_quiz()} quiz will start now." if SELECTED_QUIZ
                     else "Now choose your quiz.")
        messagebox.showinfo("Account created", f"Welcome, {username}!\n\n{next_step}", parent=reg)
        reg.destroy()

        if SELECTED_QUIZ:
            # ✅ GO STRAIGHT TO THE QUIZ (result is saved and emailed)
            start_exam(username, email)
        else:
            global LOGGED_IN_STUDENT
            LOGGED_IN_STUDENT = (username, email)
            quiz_select()

    def back():
        reg.destroy()
        login()

    ui.button(form, "Create account & start quiz" if SELECTED_QUIZ else "Create account",
              register_user).pack(fill="x")
    row = tk.Frame(form, bg=ui.CARD)
    row.pack(fill="x", pady=(14, 0))
    tk.Label(row, text="Already have an account?", bg=ui.CARD, fg=ui.MUTED,
             font=ui.font(9)).pack(side="left")
    ui.link(row, "Log in", back).pack(side="left", padx=4)

    reg.bind("<Return>", lambda e: register_user())
    user_entry.focus_set()
    reg.mainloop()


# ---------------- FORGOT PASSWORD ----------------
RESET_CODE_MINUTES = 10   # how long an emailed reset code stays valid
RESET_MAX_TRIES = 5       # wrong codes allowed before a new code is needed


def mask_email(email):
    """j***@gmail.com - shows where the code went without revealing the full address."""
    name, _, domain = email.partition("@")
    return (name[:1] + "***@" + domain) if domain else email


def run_in_background(win, work, done):
    """Runs work() in a thread (so the window does not freeze), then done(result) in the UI."""
    box = {}
    threading.Thread(target=lambda: box.setdefault("r", work()), daemon=True).start()

    def check():
        if "r" in box:
            done(box["r"])
        else:
            win.after(150, check)
    check()


def forgot_password(parent):
    parent.destroy()
    reset = {}  # user, email, code, expires, tries

    fp = ui.make_window("Reset Password - Attention Monitor", 820, 640)
    form = ui.auth_layout(fp, "Reset password",
                          "Enter your registered email. We will email you a reset code "
                          "and your username.")

    email_entry = ui.field(form, "Registered email")
    send_btn = ui.button(form, "✉  Email me a reset code", lambda: send_code(), kind="secondary")
    send_btn.pack(fill="x", pady=(0, 10))

    info = tk.Label(form, text="", bg=ui.PRIMARY_LIGHT, fg=ui.PRIMARY_DARK, font=ui.font(9, "bold"),
                    wraplength=300, justify="left", padx=10, pady=8)

    step2 = tk.Frame(form, bg=ui.CARD)
    step2.pack(fill="x")
    code_entry = ui.field(step2, "Reset code (from your email)")
    new_pass_entry = ui.field(step2, "New password", show="•")
    confirm_entry = ui.field(step2, "Confirm new password", show="•")
    for e in (code_entry, new_pass_entry, confirm_entry):
        e.config(state="disabled")
    err = error_label(form)

    def show_info(text, ok=True):
        info.config(text=text, bg=ui.PRIMARY_LIGHT if ok else "#fef2f2",
                    fg=ui.PRIMARY_DARK if ok else ui.RED_DARK)
        info.pack(fill="x", pady=(0, 12), before=step2)

    def send_code():
        email = email_entry.get().strip()
        err.config(text="")
        if not email:
            err.config(text="Enter your registered email.")
            return
        match = [(u, d) for u, d in load_users().items()
                 if d.get("email", "").lower() == email.lower()]
        if not match:
            err.config(text="No account found with that email.")
            return
        username, data = match[0]

        code = f"{secrets.randbelow(1_000_000):06d}"
        send_btn.config(state="disabled", text="Sending code...")
        fp.config(cursor="watch")

        def done(outcome):
            ok, message = outcome
            fp.config(cursor="")
            send_btn.config(state="normal", text="↻  Resend code")
            if not ok:
                reset.clear()
                show_info(message, ok=False)
                return
            reset.update(user=username, email=data["email"], code=code, tries=0,
                         expires=datetime.now() + timedelta(minutes=RESET_CODE_MINUTES))
            show_info(f"✔ We sent a 6-digit code and your username to "
                      f"{mask_email(data['email'])}.\nCheck your inbox (and Spam). "
                      f"The code is valid for {RESET_CODE_MINUTES} minutes.")
            for e in (code_entry, new_pass_entry, confirm_entry):
                e.config(state="normal")
            code_entry.delete(0, tk.END)
            code_entry.focus_set()

        run_in_background(fp, lambda: send_reset_code_email(
            data["email"], username, code, RESET_CODE_MINUTES), done)

    def reset_password():
        err.config(text="")
        if not reset:
            err.config(text="First request a reset code by email.")
            return
        if datetime.now() > reset["expires"]:
            reset.clear()
            err.config(text="This code has expired. Please request a new one.")
            return
        if code_entry.get().strip() != reset["code"]:
            reset["tries"] += 1
            left = RESET_MAX_TRIES - reset["tries"]
            if left <= 0:
                reset.clear()
                err.config(text="Too many wrong codes. Please request a new one.")
            else:
                err.config(text=f"Wrong code. {left} attempt(s) left.")
            return
        new_pass = new_pass_entry.get().strip()
        if not new_pass:
            err.config(text="Password cannot be empty.")
            return
        if new_pass != confirm_entry.get().strip():
            err.config(text="Passwords do not match.")
            return

        users = load_users()
        if reset["user"] not in users:
            err.config(text="This account no longer exists.")
            return
        users[reset["user"]]["password"] = new_pass
        save_users(users)

        username, email = reset["user"], reset["email"]
        reset.clear()
        # Confirmation email (with the username) goes out in the background
        threading.Thread(target=send_password_changed_email, args=(email, username),
                         daemon=True).start()

        messagebox.showinfo("Password changed",
                            f"Your password has been changed.\n\n"
                            f"Username: {username}\n\n"
                            f"A confirmation has been sent to {mask_email(email)}.\n"
                            f"Please log in with your new password.", parent=fp)
        fp.destroy()
        login()

    def back():
        fp.destroy()
        login()

    ui.button(form, "Reset password", reset_password, kind="success").pack(fill="x")
    ui.link(form, "← Back to login", back).pack(anchor="w", pady=(14, 0))

    email_entry.bind("<Return>", lambda e: send_code())
    confirm_entry.bind("<Return>", lambda e: reset_password())
    email_entry.focus_set()
    fp.mainloop()


# ---------------- ADMIN DASHBOARD ----------------
def record_to_result(r):
    """Turns a row from exam_records.csv back into the result dict used for emails."""
    result = {
        "username": r["Username"],
        "quiz_type": r["Quiz Type"],
        "start": datetime.strptime(r["Start Time"], TIME_FMT),
        "end": datetime.strptime(r["End Time"], TIME_FMT),
        "duration_secs": int(float(r["Exam Duration (sec)"])),
        "distractions": int(r["Distractions"]),
        "distracted_secs": float(r["Distracted Time (sec)"]),
        "ended_by": r["Ended By"],
        "answers": json.loads(r["Answers"]) if r.get("Answers") else [],
    }
    if "/" in r["Score"]:
        score, total = r["Score"].split("/")
        result["score"], result["total"] = int(score), int(total)
        result["passed"] = has_passed(result["score"], result["total"])
    return result


def make_table(parent, columns, widths):
    frame = tk.Frame(parent, bg=ui.CARD, highlightthickness=1, highlightbackground=ui.BORDER)
    frame.pack(fill="both", expand=True, padx=16, pady=(0, 16))
    table = ttk.Treeview(frame, columns=columns, show="headings", selectmode="browse")
    for col, w in zip(columns, widths):
        table.heading(col, text=col.upper())
        table.column(col, width=w, anchor="center")
    scroll = ttk.Scrollbar(frame, orient="vertical", command=table.yview)
    table.configure(yscrollcommand=scroll.set)
    table.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")
    table.tag_configure("odd", background="#f9fafb")
    table.tag_configure("limit", background="#fee2e2", foreground=ui.RED_DARK)
    return table


def toolbar(parent):
    bar = tk.Frame(parent, bg=ui.BG)
    bar.pack(fill="x", padx=16, pady=(14, 10))
    return bar


def search_box(parent, var, placeholder="Search student"):
    box = tk.Frame(parent, bg=ui.CARD, highlightthickness=1, highlightbackground=ui.BORDER,
                   highlightcolor=ui.PRIMARY)
    box.pack(side="left")
    tk.Label(box, text="\U0001F50D", bg=ui.CARD, fg=ui.MUTED, font=ui.font(10)).pack(side="left", padx=(10, 0))
    entry = tk.Entry(box, textvariable=var, relief="flat", bd=0, bg=ui.CARD, fg=ui.TEXT,
                     font=ui.font(10), width=28)
    entry.pack(side="left", padx=8, ipady=7)
    tk.Label(parent, text=placeholder, bg=ui.BG, fg=ui.MUTED, font=ui.font(9)).pack(side="left", padx=6)
    return entry


def admin_dashboard(admin_name):
    dash = ui.make_window("Admin Dashboard - Attention Monitor", 1260, 700, resizable=True)
    dash.minsize(1000, 560)

    # ---- Header bar ----
    top = tk.Frame(dash, bg=ui.SIDEBAR)
    top.pack(fill="x")
    tk.Label(top, text="\U0001F441  Attention Monitor", bg=ui.SIDEBAR, fg="white",
             font=ui.font(14, "bold")).pack(side="left", padx=20, pady=14)
    tk.Label(top, text="ADMIN", bg=ui.PRIMARY, fg="white", font=ui.font(8, "bold"),
             padx=8, pady=2).pack(side="left")

    def logout():
        dash.destroy()
        quiz_select()

    ui.button(top, "Logout", logout, kind="dark", pady=6).pack(side="right", padx=20)
    tk.Label(top, text=f"Signed in as {admin_name}", bg=ui.SIDEBAR, fg=ui.SIDEBAR_MUTED,
             font=ui.font(10)).pack(side="right")

    # ---- Stat cards ----
    stats = tk.Frame(dash, bg=ui.BG)
    stats.pack(fill="x", padx=14, pady=(16, 8))
    stat_exams = ui.stat_card(stats, "Exams taken", ui.PRIMARY)
    stat_students = ui.stat_card(stats, "Students", "#7c3aed")
    stat_score = ui.stat_card(stats, "Average score", ui.GREEN)
    stat_distract = ui.stat_card(stats, "Total distractions", ui.RED)

    tabs = ttk.Notebook(dash)
    tabs.pack(fill="both", expand=True, padx=20, pady=(8, 20))
    records_tab = tk.Frame(tabs, bg=ui.BG)
    users_tab = tk.Frame(tabs, bg=ui.BG)
    tabs.add(records_tab, text="Exam Records")
    tabs.add(users_tab, text="Users")

    # ================= EXAM RECORDS TAB =================
    rbar = toolbar(records_tab)
    search_var = tk.StringVar()
    search_box(rbar, search_var, "Filter by student name")

    rtable = make_table(records_tab, DISPLAY_HEADER, [110, 200, 65, 100, 140, 140, 95, 95, 120, 100])

    def refresh_records(*_):
        records = load_records()
        query = search_var.get().strip().lower()

        rtable.delete(*rtable.get_children())
        shown = []
        # iid = position in the CSV, so we can find the exact row again later
        for i in range(len(records) - 1, -1, -1):  # newest first
            r = records[i]
            if query not in r["Username"].lower():
                continue
            if r["Result"] == "Not passed" or "distractions" in r["Ended By"]:
                tag = ("limit",)
            else:
                tag = ("odd",) if len(shown) % 2 else ()
            shown.append(r)
            rtable.insert("", "end", iid=str(i), values=[r[c] for c in DISPLAY_HEADER], tags=tag)

        scores = []
        for r in shown:
            if "/" in r["Score"]:
                s, t = r["Score"].split("/")
                if int(t):
                    scores.append(int(s) / int(t))
        stat_exams.config(text=str(len(shown)))
        stat_students.config(text=str(len({r["Username"] for r in shown})))
        stat_score.config(text=f"{round(100 * sum(scores) / len(scores))}%" if scores else "-")
        stat_distract.config(text=str(sum(int(r["Distractions"]) for r in shown
                                          if r["Distractions"].isdigit())))

    def resend_result():
        sel = rtable.selection()
        if not sel:
            messagebox.showwarning("Send Result", "Select an exam record first.", parent=dash)
            return
        record = load_records()[int(sel[0])]
        username = record["Username"]
        user = load_users().get(username)
        if user is None:
            messagebox.showerror("Send Result",
                                 f"User '{username}' no longer exists, so there is no email to send to.",
                                 parent=dash)
            return
        email = user.get("email", "")
        if not messagebox.askyesno("Send Result",
                                   f"Send the result of {username}'s exam\n"
                                   f"({record['Start Time']}) to {email}?", parent=dash):
            return

        dash.config(cursor="watch")
        dash.update()
        ok, info = send_result_email(email, record_to_result(record))
        dash.config(cursor="")
        (messagebox.showinfo if ok else messagebox.showerror)("Send Result", info, parent=dash)

    search_var.trace_add("write", refresh_records)
    ui.button(rbar, "✉  Send Result Email", resend_result).pack(side="right")
    ui.button(rbar, "↻  Refresh", refresh_records, kind="secondary").pack(side="right", padx=8)

    # ================= USERS TAB =================
    ubar = toolbar(users_tab)
    user_count = tk.Label(ubar, text="", bg=ui.BG, fg=ui.TEXT, font=ui.font(11, "bold"))
    user_count.pack(side="left")

    user_cols = ["Username", "Email", "Role", "Exams Taken"]
    utable = make_table(users_tab, user_cols, [220, 360, 140, 140])

    def refresh_users():
        users = load_users()
        exams = {}
        for r in load_records():
            exams[r["Username"]] = exams.get(r["Username"], 0) + 1

        utable.delete(*utable.get_children())
        for n, (name, data) in enumerate(sorted(users.items(), key=lambda kv: kv[0].lower())):
            utable.insert("", "end", iid=name, tags=("odd",) if n % 2 else (),
                          values=[name, data.get("email", ""),
                                  data.get("role", "student").title(), exams.get(name, 0)])
        user_count.config(text=f"{len(users)} account(s)")

    def delete_user():
        sel = utable.selection()
        if not sel:
            messagebox.showwarning("Delete User", "Select a user first.", parent=dash)
            return
        username = sel[0]
        users = load_users()
        if username not in users:
            refresh_users()
            return
        if users[username].get("role") == "admin":
            messagebox.showerror("Delete User", "Admin accounts cannot be deleted here.", parent=dash)
            return

        records = load_records()
        user_records = [r for r in records if r["Username"] == username]

        if user_records:
            # Yes = account + records, No = account only, Cancel = nothing
            answer = messagebox.askyesnocancel(
                "Delete User",
                f"Delete the account '{username}'?\n\n"
                f"This user has {len(user_records)} exam record(s).\n"
                f"Also delete their exam records?\n\n"
                f"Yes = delete account AND records\n"
                f"No = delete account, keep records\n"
                f"Cancel = do nothing",
                icon="warning", parent=dash)
            if answer is None:
                return
            delete_records = answer
        else:
            if not messagebox.askyesno("Delete User", f"Delete the account '{username}'?",
                                       icon="warning", parent=dash):
                return
            delete_records = False

        del users[username]
        save_users(users)
        if delete_records:
            save_records([r for r in records if r["Username"] != username])

        refresh_users()
        refresh_records()
        messagebox.showinfo("Delete User", f"'{username}' has been deleted.", parent=dash)

    ui.button(ubar, "\U0001F5D1  Delete User", delete_user, kind="danger").pack(side="right")
    ui.button(ubar, "↻  Refresh", refresh_users, kind="secondary").pack(side="right", padx=8)

    refresh_records()
    refresh_users()
    dash.mainloop()


# ---------------- LOGIN WINDOW ----------------
def login():
    """One login page for everyone: admins go to the dashboard, students to their quiz."""
    win = ui.make_window("Login - Attention Monitor", 820, 560)
    if SELECTED_QUIZ:
        form = ui.auth_layout(win, "Welcome back",
                              f"Students: log in to start your {current_quiz()} quiz.\n"
                              f"Admins: log in to open the dashboard.",
                              badge=f"Quiz: {current_quiz()}")
    else:
        form = ui.auth_layout(win, "Welcome back",
                              "Log in with your username and password.\n"
                              "Admins go to the dashboard; students choose their quiz next.")

    user_entry = ui.field(form, "Username")
    pass_entry = ui.field(form, "Password", show="•")

    forgot_row = tk.Frame(form, bg=ui.CARD)
    forgot_row.pack(fill="x", pady=(0, 6))
    err = error_label(form)

    def check_login():
        username = user_entry.get().strip()
        password = pass_entry.get().strip()
        users = load_users()

        if username not in users or users[username]["password"] != password:
            err.config(text="Invalid username or password.")
            return

        is_admin = users[username].get("role") == "admin"
        email = users[username].get("email", "")

        win.destroy()
        if is_admin:
            # ✅ ADMIN: SEE EVERYONE WHO TOOK THE EXAM
            admin_dashboard(username)
        elif SELECTED_QUIZ:
            # ✅ STUDENT WITH A QUIZ CHOSEN: START IT (result is saved and emailed)
            start_exam(username, email)
        else:
            # ✅ STUDENT, NO QUIZ YET: CHOOSE ONE, THEN THE EXAM STARTS
            global LOGGED_IN_STUDENT
            LOGGED_IN_STUDENT = (username, email)
            quiz_select()

    def back_to_quizzes():
        win.destroy()
        quiz_select()

    ui.link(forgot_row, "Forgot password?", lambda: forgot_password(win)).pack(side="right")

    ui.button(form, "Log in", check_login).pack(fill="x")

    row = tk.Frame(form, bg=ui.CARD)
    row.pack(fill="x", pady=(14, 0))
    tk.Label(row, text="New student?", bg=ui.CARD, fg=ui.MUTED, font=ui.font(9)).pack(side="left")
    ui.link(row, "Create an account", lambda: register_window(win)).pack(side="left", padx=4)

    ui.link(form, "← Back to quiz selection", back_to_quizzes, fg=ui.MUTED).pack(
        anchor="w", pady=(12, 0))

    win.bind("<Return>", lambda e: check_login())
    user_entry.focus_set()
    win.mainloop()


# ---------------- START APP ----------------
if __name__ == "__main__":
    quiz_select()
