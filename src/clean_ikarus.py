"""Turn my Ikarus habit-tracker export into one row per day.

Input : data/raw/ikarus/ikarus_export.csv  (one row per Supabase table, json_agg, not in the repo)
Output: data/processed/daily_habits.csv

Ikarus is a habit tracker I built. Paper-notebook pages (Dec 2025 - Jul 2026) were photographed
and transcribed into it; the notebook's numeric columns (sleep, study hours, screen time,
steps) were stored as journal text and are parsed here.

Habit cell status: 1 = done, 2 = marked X (not done), missing = left blank (unknown).

Privacy: only the habits in KEEP are exported (allowlist); every other habit column is ignored
before anything is written. Free-text journal content and monthly notes are never exported.
"""
from __future__ import annotations

import csv
import html
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/ikarus/ikarus_export.csv"
OUT = ROOT / "data/processed/daily_habits.csv"

# allowlist: only these (renamed) habits are exported
KEEP = {"workout", "abs", "mobility", "cardio", "reading", "french", "study", "meditation",
        "no_sugar", "no_cheat", "no_doomscroll", "neck", "social_video", "first_sunlight",
        "no_fidgeting", "no_nail_biting", "socialize", "ikarus_dev"}
RENAME = {
    "weight t": "workout", "30 dk kitap": "kitap",
    "no doom scroll": "no_doomscroll", "no doomscroll": "no_doomscroll", "no scrolldoom": "no_doomscroll",
    "vid": "social_video", "social skills için video": "social_video",
    "i̇karus": "ikarus_dev", "tırnaklarınla oynama": "no_nail_biting", "no fidgeting": "no_fidgeting",
    "no cheat": "no_cheat", "no sugar": "no_sugar", "günü görme ilk": "first_sunlight",
    "fr": "french", "ders": "study", "kitap": "reading", "med": "meditation",
}
NUMERIC = {"sleep_h": "Uyku", "study_h": "Ders", "screen_h": "Ekran", "steps_k": "Adım"}
# transcription errors found during cleaning (value landed in the wrong column)
BAD_VALUES = {("2025-12-20", "study_h")}


def load_tables() -> dict[str, pd.DataFrame]:
    csv.field_size_limit(10**9)
    raw = pd.read_csv(RAW, engine="python")
    return {r.table_name: pd.DataFrame(json.loads(html.unescape(r.data)))
            for r in raw.itertuples() if isinstance(r.data, str)}


def number_after(text: str, key: str) -> float | None:
    m = re.search(key + r"[^:\n]*:\s*([0-9.,]+)", text)
    if not m:
        return None
    try:
        return float(m.group(1).replace(",", ".").rstrip("."))
    except ValueError:
        return None


def main() -> pd.DataFrame:
    t = load_tables()
    habits = t["habits"].copy()
    habits["n"] = habits["name"].str.lower().str.strip()
    habits["n"] = habits.n.map(lambda x: RENAME.get(x, x)).map(lambda x: RENAME.get(x, x))
    habits = habits[habits.n.isin(KEEP)]

    marks = t["habit_marks"].merge(habits[["id", "n"]], left_on="habit_id", right_on="id")
    marks["v"] = marks.status.map({1: 1, 2: 0})
    wide = marks.pivot_table(index="day", columns="n", values="v", aggfunc="max")

    j = t["journal_entries"]
    nums = pd.DataFrame({c: j.content.map(lambda s, k=k: number_after(s, k)) for c, k in NUMERIC.items()})
    nums.index = j.day

    df = wide.join(nums, how="outer")
    for day, col in BAD_VALUES:
        if day in df.index:
            df.loc[day, col] = None
    df.index = pd.to_datetime(df.index)
    df.index.name = "date"
    df = df.sort_index()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT)
    return df


if __name__ == "__main__":
    d = main()
    print(f"{len(d)} days, {d.index.min().date()} -> {d.index.max().date()}, columns: {list(d.columns)}")
