"""Measures how well the live workflow classifies a labelled set of tickets.

    python eval/run_eval.py                    # posts eval/tickets.jsonl to the webhook

Each ticket goes through the real workflow (and the real API, so it costs a few
cents and needs ANTHROPIC_API_KEY in .env). Results go to eval/results.csv.
"""

import argparse
import csv
import json
import urllib.request
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent


def classify(url, t):
    payload = {"name": "Eval", "email": f"eval+{t['id']}@example.com", "channel": "eval",
               "subject": t["subject"], "message": t["message"]}
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.loads(r.read())["ticket"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:5678/webhook/ticket")
    parser.add_argument("--file", default=HERE / "tickets.jsonl", type=Path)
    args = parser.parse_args()

    tickets = [json.loads(line) for line in args.file.read_text().splitlines() if line.strip()]
    rows, misses = [], Counter()
    for t in tickets:
        got = classify(args.url, t)
        row = {"id": t["id"], "subject": t["subject"],
               "expected_category": t["category"], "got_category": got["category"],
               "expected_priority": t["priority"], "got_priority": got["priority"],
               "classified_by": got["classified_by"]}
        rows.append(row)
        if row["expected_category"] != row["got_category"]:
            misses[f"{row['expected_category']} -> {row['got_category']}"] += 1
        mark = "ok " if (row["expected_category"], row["expected_priority"]) == \
                        (row["got_category"], row["got_priority"]) else "MISS"
        print(f"{mark} #{t['id']:>2} {t['subject'][:40]:40} "
              f"{got['category']}/{got['priority']} (expected {t['category']}/{t['priority']})")

    n = len(rows)
    cat = sum(r["expected_category"] == r["got_category"] for r in rows)
    pri = sum(r["expected_priority"] == r["got_priority"] for r in rows)
    p1_true = [r for r in rows if r["expected_priority"] == "P1"]
    p1_hit = sum(r["got_priority"] == "P1" for r in p1_true)
    fallback = sum(r["classified_by"] == "fallback" for r in rows)

    print(f"\nCategory accuracy: {cat}/{n} ({cat / n:.0%})")
    print(f"Priority accuracy: {pri}/{n} ({pri / n:.0%})")
    print(f"P1 recall (urgent tickets caught): {p1_hit}/{len(p1_true)}")
    print(f"Fell back to a person (AI step failed): {fallback}")
    if misses:
        print("Category mix-ups:", dict(misses))

    out = HERE / "results.csv"
    with out.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
