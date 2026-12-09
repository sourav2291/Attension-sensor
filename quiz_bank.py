"""Question banks, no-repeat question selection and the pass mark.

quizzes.json holds two kinds of quiz:
  * a plain list of questions                       (Python, Maths)
  * {"countries": {name: [...]}, "per_exam": 25}     (General Knowledge: every question
                                                     is about the country chosen)

question_history.json remembers which questions each student has already had,
so every new attempt uses questions they have not seen before. Only when a
student has seen a whole bank do the questions they saw longest ago come back.
"""
import json
import math
import os
import random
from datetime import datetime

from attension_sensor import app_dir

QUIZZES_FILE = os.path.join(app_dir(), "quizzes.json")
HISTORY_FILE = os.path.join(app_dir(), "question_history.json")

EXAM_SIZE = 25          # questions per exam
PASS_RATIO = 18 / 25    # 18 out of 25 to pass


def pass_mark(total):
    """Minimum correct answers needed to pass (18 for a 25-question exam)."""
    return math.ceil(total * PASS_RATIO - 1e-9)


def has_passed(score, total):
    return total > 0 and score >= pass_mark(total)


# ---------------- BANKS ----------------
def load_quizzes():
    if not os.path.exists(QUIZZES_FILE):
        return {}
    with open(QUIZZES_FILE, encoding="utf-8") as f:
        return json.load(f)


def countries_for(quiz_name, quizzes=None):
    """Country names for a quiz with country banks, else []."""
    quiz = (quizzes or load_quizzes()).get(quiz_name)
    return list(quiz["countries"]) if isinstance(quiz, dict) else []


def exam_size(quiz_name, quizzes=None):
    quiz = (quizzes or load_quizzes()).get(quiz_name)
    if isinstance(quiz, dict):
        return quiz.get("per_exam", EXAM_SIZE)
    return min(EXAM_SIZE, len(quiz or []))


def quiz_label(quiz_name, country=None):
    return f"{quiz_name} ({country})" if country else quiz_name


# ---------------- HISTORY ----------------
def _load_history():
    if not os.path.exists(HISTORY_FILE):
        return {}
    try:
        with open(HISTORY_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (ValueError, OSError):
        return {}


def _save_history(history):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2, ensure_ascii=False)


def _pick(bank, count, seen):
    """Unseen questions first (random order); then the ones seen longest ago."""
    unseen = [q for q in bank if q["question"] not in seen]
    random.shuffle(unseen)
    picked = unseen[:count]
    if len(picked) < count:
        rest = [q for q in bank if q["question"] in seen]
        rest.sort(key=lambda q: seen[q["question"]])  # oldest first
        picked += rest[:count - len(picked)]
    return picked


def _shuffled_options(q):
    """Copy of the question with its options in a random order."""
    order = list(range(len(q["options"])))
    random.shuffle(order)
    return {"question": q["question"],
            "options": [q["options"][i] for i in order],
            "answer": order.index(q["answer"])}


def build_exam(username, quiz_name, country=None):
    """Picks this student's questions for a new attempt and marks them as seen."""
    quizzes = load_quizzes()
    quiz = quizzes.get(quiz_name)
    if not quiz:
        return []

    history = _load_history()
    user_hist = history.setdefault(username, {})
    now = datetime.now().isoformat(timespec="seconds")

    if isinstance(quiz, dict):  # one bank per country: all questions about that country
        country = country or next(iter(quiz["countries"]))
        parts = [(f"{quiz_name}/{country}", quiz["countries"].get(country, []),
                  quiz.get("per_exam", EXAM_SIZE))]
    else:
        parts = [(quiz_name, quiz, EXAM_SIZE)]

    questions = []
    for key, bank, count in parts:
        seen = user_hist.setdefault(key, {})
        picked = _pick(bank, min(count, len(bank)), seen)
        for q in picked:
            seen[q["question"]] = now
        questions += picked

    _save_history(history)
    random.shuffle(questions)  # mix world and country questions
    return [_shuffled_options(q) for q in questions]
