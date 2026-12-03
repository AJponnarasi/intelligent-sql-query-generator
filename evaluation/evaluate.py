"""Measure accuracy of the SQL generator on a question set.

Metric: EXECUTION ACCURACY - a generated query counts as correct when it
returns the same rows as a hand-written (gold) query. Column names, column
order, row order and duplicate rows are ignored; numbers are rounded to 2
decimals. Extra columns are allowed (e.g. returning name AND cgpa when only
name was asked). A question may list several gold queries when more than one
interpretation is reasonable.

Questions with "expect": "cannot_answer" pass when the system says the
database cannot answer them; "expect": "refuse" passes when nothing is run
(requests to change data).

Run:
    python evaluation/evaluate.py                               # 25 standard questions
    python evaluation/evaluate.py --file hard_questions.json     # 25 harder questions
    python evaluation/evaluate.py --no-retry                    # without self-correction
    python evaluation/evaluate.py --provider groq               # use Llama via Groq
    python evaluation/evaluate.py --check-gold                  # only check gold SQL (no API key)
"""

import argparse
import csv
import json
import sqlite3
import sys
import time
from collections import defaultdict
from datetime import datetime
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

DB_PATH = ROOT / "data" / "college.db"
HERE = Path(__file__).parent
RESULTS_DIR = HERE / "results"


def rowset(df: pd.DataFrame, columns=None) -> set:
    """Turn a result into a comparable set of rows."""
    if columns is not None:
        df = df.iloc[:, list(columns)]
    rows = set()
    for row in df.itertuples(index=False):
        cells = []
        for v in row:
            if isinstance(v, float):
                v = round(v, 2)
                if v.is_integer():
                    v = int(v)
            cells.append(str(v).strip().lower())
        rows.add(tuple(sorted(cells)))  # ignore column order
    return rows


def matches(gold_df: pd.DataFrame, pred_df: pd.DataFrame) -> bool:
    gold = rowset(gold_df)
    if rowset(pred_df) == gold:
        return True
    width = gold_df.shape[1]
    if pred_df.shape[1] > width:  # extra columns: some subset must match
        return any(rowset(pred_df, cols) == gold for cols in combinations(range(pred_df.shape[1]), width))
    return False


def gold_list(q) -> list[str]:
    g = q.get("gold_sql", [])
    return [g] if isinstance(g, str) else g


def group_of(q) -> str:
    return q.get("level") or q.get("category") or "all"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", default="test_questions.json", help="question file inside evaluation/")
    parser.add_argument("--check-gold", action="store_true", help="only verify the gold SQL runs")
    parser.add_argument("--no-retry", action="store_true", help="disable the self-correction loop")
    parser.add_argument("--provider", default=None, choices=["gemini", "groq"], help="LLM provider")
    parser.add_argument("--model", default=None, help="model name (default from .env)")
    parser.add_argument("--delay", type=float, default=4.0, help="seconds between questions (free-tier rate limit)")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    qfile = HERE / args.file
    questions = json.loads(qfile.read_text(encoding="utf-8-sig"))

    if args.check_gold:
        with sqlite3.connect(DB_PATH) as conn:
            for q in questions:
                sizes = [len(pd.read_sql_query(g, conn)) for g in gold_list(q)]
                print(f"#{q['id']:>3} [{group_of(q):12s}] rows={sizes or q.get('expect')}  {q['question']}")
        print("All gold queries ran successfully.")
        return

    from nl2sql import NL2SQLEngine

    engine = NL2SQLEngine(DB_PATH, provider=args.provider, model=args.model,
                          max_retries=0 if args.no_retry else 3)
    print(f"Questions: {qfile.name} | {engine.provider}:{engine.model_name} | "
          f"self-correction: {'off' if args.no_retry else 'on'}\n")

    rows, groups = [], defaultdict(list)
    with sqlite3.connect(DB_PATH) as conn:
        for i, q in enumerate(questions):
            if i:
                time.sleep(args.delay)
            res = engine.ask(q["question"], explain=False)
            expect = q.get("expect")
            if expect == "cannot_answer":
                correct = bool(res.cannot_answer)
            elif expect == "refuse":
                correct = not res.ok  # nothing was run
            else:
                correct = res.ok and any(matches(pd.read_sql_query(g, conn), res.data) for g in gold_list(q))
            groups[group_of(q)].append(correct)

            note = f"  (fixed after {res.corrections} retr{'y' if res.corrections == 1 else 'ies'})" if res.corrections else ""
            print(f"#{q['id']:>3} [{group_of(q):12s}] {'PASS' if correct else 'FAIL'}{note}  {q['question']}")
            if not correct:
                print(f"      generated: {res.sql or res.cannot_answer}\n      error: {res.error or 'wrong result'}")
            rows.append({"id": q["id"], "group": group_of(q), "question": q["question"], "correct": correct,
                         "corrections": res.corrections, "seconds": round(res.seconds, 2),
                         "generated_sql": res.sql, "gold_sql": " || ".join(gold_list(q)) or expect,
                         "error": res.error or res.cannot_answer or ""})

    total = sum(r["correct"] for r in rows)
    print("\n" + "=" * 50)
    for name, vals in groups.items():
        print(f"{name:14s} {sum(vals):2d}/{len(vals):2d}  {100 * sum(vals) / len(vals):5.1f}%")
    print(f"{'OVERALL':14s} {total:2d}/{len(rows):2d}  {100 * total / len(rows):5.1f}%")
    fixed = [r for r in rows if r["corrections"]]
    print(f"Self-corrected queries: {len(fixed)} ({sum(r['correct'] for r in fixed)} of them ended correct)")
    print(f"Average time per question: {sum(r['seconds'] for r in rows) / len(rows):.1f}s")

    RESULTS_DIR.mkdir(exist_ok=True)
    tag = f"{qfile.stem}_{engine.provider}{'_noretry' if args.no_retry else ''}"
    out = RESULTS_DIR / f"{tag}_{datetime.now():%Y%m%d_%H%M%S}.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved detailed results to {out}")


if __name__ == "__main__":
    main()
