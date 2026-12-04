"""Clean my own workout log exported from the Notch app (Supabase) into one row per set.

Input : data/raw/notch/notch_export.csv  (single-cell json_agg export, not in the repo)
Output: data/processed/notch_sets.csv

Export query (run in the Supabase SQL editor, filtered to my own account):
    select json_agg(t) from (
      select w.date, w.name as workout_name, w.duration_minutes,
             e.order_index, e.name as exercise, e.canonical_exercise_name,
             e.muscle_group, e.load_type, e.weight_unit,
             s.set_number, s.weight_kg, s.reps
      from workouts w join exercises e on e.workout_id = w.id
                      join sets s on s.exercise_id = e.id
      where w.user_id = '<my id>') t;

Cleaning decisions:
  * 1 Aug - 21 Sep 2026 is dropped: I was building the app and most entries were test data
    (e.g. bench press logged at 1 kg). Self-reported: entries after 22 Sep are ~90% real.
  * exercise names use canonical_exercise_name, falling back to the raw name
  * the 2 sets logged in lbs are converted to kg
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/notch/notch_export.csv"
OUT = ROOT / "data/processed/notch_sets.csv"

TEST_START, TEST_END = pd.Timestamp("2026-08-01"), pd.Timestamp("2026-09-21")
KEEP = ["date", "workout_name", "duration_minutes", "exercise", "muscle_group",
        "load_type", "set_number", "weight_kg", "reps"]


def main() -> pd.DataFrame:
    csv.field_size_limit(10**9)
    cell = pd.read_csv(RAW, engine="python").iloc[0, 0]
    df = pd.DataFrame(json.loads(cell))
    df["date"] = pd.to_datetime(df["date"])

    df = df[(df.date < TEST_START) | (df.date > TEST_END)].copy()
    df["exercise"] = df["canonical_exercise_name"].fillna(df["exercise"])
    lbs = df["weight_unit"].eq("lbs")
    df.loc[lbs, "weight_kg"] = (df.loc[lbs, "weight_kg"] * 0.4536).round(1)

    df = df[KEEP].copy()
    df["failed"] = df.reps == 0
    df["source"] = "notch"
    df = df.sort_values(["date", "exercise", "set_number"]).reset_index(drop=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False)
    return df


if __name__ == "__main__":
    d = main()
    print(f"{len(d)} sets, {d.date.nunique()} sessions, {d.date.min().date()} -> {d.date.max().date()}")
