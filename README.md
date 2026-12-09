# Attention Sensor – Monitored Quiz App

A desktop quiz app that watches the student through the webcam while they answer,
counts distractions, and emails the result (with a PDF certificate if they pass).

## Features

- **Live attention monitoring** (OpenCV + MediaPipe Face Mesh). A distraction is counted when:
  - the eyes stay closed for 2 seconds,
  - the head turns away for 0.3 seconds,
  - the face is out of view for 1 second,
  - **another person** appears on camera for 0.5 seconds.
- **Quizzes**: General Knowledge (choose a country: World, India, Japan, USA, UK, Australia),
  Python, Maths and Automotive. Every exam has **25 questions**; the pass mark is **18 / 25**.
- **No repeated questions**: each student gets questions they have not seen before, and the
  answer options are shuffled every time.
- **Results by email**: passing students get a printable **PDF certificate**; others get their
  score and answers.
- **Admin dashboard**: every exam (score, result, distractions, time), search, resend a result,
  and delete users.
- **Password reset by email**: a 6-digit code (valid 10 minutes) is sent to the registered email.

## Requirements

- Windows 10 or 11 with a webcam
- Python 3.10 or 3.11 (MediaPipe 0.10.21 does not support newer versions)

## Setup

```powershell
git clone https://github.com/sourav2291/Attension-sensor.git
cd Attension-sensor
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
```

### 1. Admin account

On first run the app creates `users.json` from `users.example.json`, with this admin login:

| Username | Password |
|---|---|
| `ADMIN` | `change-me` |

**Change it straight away**: open `users.json` and set your own password and email for `ADMIN`.

### 2. Email (needed for results, certificates and password reset)

1. Copy `email_config.example.json` to `email_config.json`.
2. Use a Gmail account with **2-Step Verification** turned on.
3. Create an **App Password** at <https://myaccount.google.com/apppasswords>.
4. Put the Gmail address and the 16-character App Password into `email_config.json`.

`email_config.json` is listed in `.gitignore`, so it is never uploaded.

## Run

```powershell
python login.py
```

1. Choose a quiz (and a country for General Knowledge).
2. Log in, or create an account. Admins log in on the same page and go to the dashboard.
3. Answer the questions while the camera monitors attention, then submit.

To test only the camera monitor: `python attension_sensor.py`

## Adding questions

Questions live in `quizzes.json`. Each question looks like this (`answer` is the position of the
correct option: 0 = A, 1 = B, 2 = C, 3 = D):

```json
{"question": "What is the capital of Japan?", "options": ["Osaka", "Kyoto", "Tokyo", "Nara"], "answer": 2}
```

- Add a new list at the top level for a new quiz; it appears on the first screen automatically.
- Add a new country under `"General Knowledge"` → `"countries"`.
- Every 25 extra questions gives each student one more exam with no repeats.

## Project files

| File | What it does |
|---|---|
| `login.py` | Start here: quiz/country choice, login, registration, password reset, admin dashboard |
| `quiz_app.py` | The quiz window with the live camera panel and the result screen |
| `attension_sensor.py` | Attention detection and saving exam records |
| `quiz_bank.py` | Picks each student's questions without repeats; pass mark |
| `certificate.py` | Draws the PDF certificate |
| `email_sender.py` | Result, certificate and password-reset emails |
| `ui_theme.py` | Shared colours, fonts and styled widgets |
| `quizzes.json` | All quiz questions |

Data files created while the app runs (`users.json`, `exam_records.csv`,
`question_history.json`) are private and are not uploaded to GitHub.
