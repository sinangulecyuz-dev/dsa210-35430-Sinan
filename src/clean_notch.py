"""Clean my own workout log exported from the Notch app (Supabase) into one row per set.

Input : data/raw/notch/notch_export.csv  (single-cell json_agg export, not in the repo)
Output: data/processed/notch_sets.csv

Export query (run in the Supabase SQL editor, filtered to my own account):
    select json_agg(t) from (
      select w.created_at as workout_created, w.status, w.name as workout_name, w.duration_minutes,
             e.order_index, e.name as exercise, e.canonical_exercise_name,
             e.muscle_group, e.load_type, e.weight_unit,
             s.set_number, s.weight_kg, s.reps
      from workouts w join exercises e on e.workout_id = w.id
                      join sets s on s.exercise_id = e.id
      where w.user_id = '<my id>') t;

Cleaning decisions:
  * the session date is the day the workout was STARTED (created_at, Istanbul time). The app's own
    `date` field stores the day "finish" was pressed, up to 7 days later for some workouts; the
    habit tracker agrees with the start day (e.g. 3 Apr 2026, not 4 Apr).
  * unfinished drafts are dropped
  * 1 Aug - 21 Sep 2026 is dropped: I was building the app and most entries were test data
    (e.g. bench press logged at 1 kg). Self-reported: entries after 22 Sep are ~90% real.
  * two later entries are also test data (confirmed by me, both saved with 0 min duration):
    the 22 Sep 2026 pull-up/chin-up workout and the separate Bench Press entry on 29 Sep 2026
  * exercise names use canonical_exercise_name, falling back to the raw name
  * the only 2 sets marked "lbs" (Lat Pulldown, 15 Oct 2026) were entered in kg with the wrong
    unit selected (60/70 kg fits the next sessions: 70/77, then 84). They are kept as kg.
  * Lat Pulldown on 4 Oct 2026 was done at a different gym (McFit) on a different machine.
    These sets are kept but relabelled "Lat Pulldown (other machine)" so they do not distort
    the main strength series. From 15 Oct 2026 all sessions are at the Sabancı University gym.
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
    df = df[df["status"] == "finished"].copy()
    df["date"] = (pd.to_datetime(df["workout_created"], utc=True, format="ISO8601")
                  .dt.tz_convert("Europe/Istanbul").dt.tz_localize(None).dt.normalize())

    df = df[(df.date < TEST_START) | (df.date > TEST_END)].copy()
    df["exercise"] = df["canonical_exercise_name"].fillna(df["exercise"])
    late_test = df["date"].eq(pd.Timestamp("2026-09-22")) | (
        df["date"].eq(pd.Timestamp("2026-09-29")) & df["exercise"].eq("Bench Press"))
    df = df[~late_test].copy()
    other = df["exercise"].eq("Lat Pulldown") & df["date"].isin(pd.to_datetime(["2026-10-04"]))
    df.loc[other, "exercise"] = "Lat Pulldown (other machine)"
    # "lbs" entries are unit mistakes (see docstring) -> values are already kg, no conversion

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
