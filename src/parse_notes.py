"""Parse the free-text gym log from iPhone Notes (Sep 2025 - Mar 2026) into one row per set.

Input : data/raw/gym_notes.txt   (not in the repo, personal raw data)
Output: data/processed/notes_sets.csv

The log is a single block of Turkish/English free text, e.g.
    "2.10.2025 incline bench 28x10 tekrar 28x10 28x8 fly makinesi 3.delik 6x9 ..."
Sessions start with a date ("2.10.2025", "1 MART", "7MART"). Inside a session an exercise
name is followed by sets written as WEIGHTxREPS. Bodyweight moves (pull-up, dips, leg raise)
are written as bare rep counts ("Pull-up 9 10 7").

Manual corrections (documented in the README):
  * "13.04.2026" sits between 10 and 15 March -> typo for 13.03.2026
  * the first "13.11.2025" block is a word-for-word copy of 27.10.2025 (template) -> dropped
  * the undated "YENİSPLİT" block after 22.12.2025: "Gün 1" is a plan (names only, ignored);
    "Gün2" is a real session, dated 24.12.2025 from the Ikarus journal (d1 = 22.12, d2 = 24.12)
  * sets logged as "x0" mean the set failed -> kept with reps=0, flagged failed=True
  * planned-but-not-logged lines ("Rear Delt Raise - 3 x 12-15") produce no sets
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/gym_notes.txt"
OUT = ROOT / "data/processed/notes_sets.csv"

DATE_RE = re.compile(r"(\d{1,2}\.\d{1,2}\.20\d{2})|(\d{1,2}) ?(MART|mart|Mart)\b")
SET_RE = re.compile(r"(\d+(?:\.\d+)?)\s?x\s?(\d+)")
BODYWEIGHT = {"pull-up": "Pull-Up", "dips": "Dips", "hanging leg raise": "Hanging Leg Raise"}

# free-text exercise names -> one canonical English name (same vocabulary as Notch where possible)
CANON = [
    (r"incline (dumbell |dumbbell )?(bench|press)", "Incline Dumbbell Press"),
    (r"fly makinesinde curl", "Cable Curl"),
    (r"fly makinesi|cable fly", "Cable Fly"),
    (r"cable ?lateral", "Cable Lateral Raise"),
    (r"lateral", "Lateral Raise"),
    (r"(sırt dayamalı )?(triceps )?push ?down|triceps pushdown", "Triceps Pushdown"),
    (r"overhead triceps|dumbel overhead", "Overhead Triceps Extension"),
    (r"lat pulldown", "Lat Pulldown"),
    (r"low ?row|single arm low row", "Single Arm Low Row"),
    (r"alpl?n? haraket|alple row|machine row|row makine|^row\b", "Machine Row"),
    (r"face pul", "Face Pull"),
    (r"hammer curl", "Hammer Curl"),
    (r"bench curl|ayakta curl|sehpalı curl|bicepd? curl", "Dumbbell Curl"),
    (r"bilek", "Wrist Curl"),
    (r"squat", "Squat"),
    (r"romanian", "Dumbbell Romanian Deadlift"),
    (r"leg extention|leg extension", "Leg Extension"),
    (r"leg curl", "Leg Curl"),
    (r"adductor|am kapama", "Hip Adductor"),
    (r"omuz ?dumbell press|shoulder press", "Dumbbell Shoulder Press"),
    (r"chest press", "Chest Press"),
    (r"shrug", "Shrug"),
    (r"rear delt", "Rear Delt Raise"),
]


def canon(name: str) -> str | None:
    n = name.lower()
    for pat, c in CANON:
        if re.search(pat, n):
            return c
    return None


def split_sessions(text: str) -> list[tuple[pd.Timestamp, str]]:
    marks = list(DATE_RE.finditer(text))
    out = []
    for i, m in enumerate(marks):
        if m.group(1):
            d, mo, y = m.group(1).split(".")
            date = pd.Timestamp(int(y), int(mo), int(d))
        else:
            date = pd.Timestamp(2026, 3, int(m.group(2)))
        body = text[m.end(): marks[i + 1].start() if i + 1 < len(marks) else len(text)]
        out.append((date, body))
    return out


def parse_session(date: pd.Timestamp, body: str) -> list[dict]:
    rows = []
    # bodyweight moves: "Pull-up 9 10 7"
    for key, name in BODYWEIGHT.items():
        m = re.search(re.escape(key) + r"((?:\s+\d{1,2}\b)+)", body, flags=re.I)
        if m:
            for i, r in enumerate(m.group(1).split(), 1):
                rows.append(dict(date=date, exercise=name, set_number=i, weight_kg=0.0,
                                 reps=int(r), load_type="bodyweight"))
    # weighted moves: text between set groups is the exercise name
    pos, current = 0, None
    set_no = 0
    for m in SET_RE.finditer(body):
        gap = body[pos:m.start()]
        label = re.sub(r"\b(tekrar|yeni makine|range of m.*?|baz al|bundan sonra bu)\b", " ", gap, flags=re.I)
        c = canon(label) if re.search(r"[A-Za-zçğışöüÇĞİŞÖÜ]{3,}", label) else None
        if c and c != current:
            current, set_no = c, 0
        pos = m.end()
        if current is None:
            continue
        set_no += 1
        reps = int(m.group(2))
        rows.append(dict(date=date, exercise=current, set_number=set_no,
                         weight_kg=float(m.group(1)), reps=reps, load_type="external"))
    return rows


def main() -> pd.DataFrame:
    text = RAW.read_text(encoding="utf-8")
    sessions = split_sessions(text)

    fixed, seen_1311 = [], False
    for date, body in sessions:
        if date == pd.Timestamp(2026, 4, 13):          # typo -> 13 March
            date = pd.Timestamp(2026, 3, 13)
        if date == pd.Timestamp(2025, 11, 13) and not seen_1311:
            seen_1311 = True                           # first 13.11 block = copy of 27.10
            continue
        # After 22.12 an undated "YENİSPLİT" block follows: "Gün 1" lists exercise names only (plan),
        # "Gün2" is a real back/biceps session. Ikarus journal marks d1 on 22.12 and d2 on 24.12,
        # so Gün2 is dated 24.12.2025.
        parts = re.split(r"YEN[İI]SPL[İI]T", body)
        fixed.append((date, parts[0]))
        if len(parts) > 1:
            day2 = re.split(r"G[üu]n ?2", parts[1], maxsplit=1)
            if len(day2) > 1:
                fixed.append((pd.Timestamp(2025, 12, 24), day2[1]))

    rows = [r for d, b in fixed for r in parse_session(d, b)]
    df = pd.DataFrame(rows)
    df["failed"] = df.reps == 0
    df["source"] = "iphone_notes"
    df = df.sort_values(["date", "exercise", "set_number"]).reset_index(drop=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False)
    return df


if __name__ == "__main__":
    d = main()
    print(f"{len(d)} sets, {d.date.nunique()} sessions, {d.date.min().date()} -> {d.date.max().date()}")
