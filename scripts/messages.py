"""One short encouraging sentence per student, kept apart from the grading.

    python3 messages.py "<exam folder>"           -> בדיקה/משפטי סיכום.csv (+ .txt)
    python3 messages.py "<exam folder>" --check   -> validate only

Reads נתונים/messages.json ({"s01": "...", "s02": "..."}), written by Claude after the grading is final, and the
students' JSON files for the name and total. It never changes a student's JSON, PDF or the class summary: the
sentences are a parallel track the teacher can paste into a report card, a message or a gradebook comment.

Rules checked: one sentence per graded student, at most MAX_LEN characters (Hebrew letters, digits, spaces and
punctuation all count), and the student's total appears in the sentence.
"""
import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import data_dir, load_json, out_dir  # noqa: E402

MAX_LEN = 80


def students(folder):
    d = data_dir(folder)
    out = []
    for p in sorted(d.glob("s[0-9]*.json")):
        s = load_json(p)
        out.append((s["id"], s.get("student") or s["id"], s.get("total")))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--check", action="store_true", help="validate only, write nothing")
    a = ap.parse_args()
    folder = Path(a.folder)
    path = data_dir(folder) / "messages.json"
    if not path.exists():
        raise SystemExit(f"missing {path}: write one sentence per student id first")
    msgs = load_json(path)
    errors, rows = [], []
    for sid, name, total in students(folder):
        m = (msgs.get(sid) or "").strip()
        if not m:
            errors.append(f"{sid} {name}: no sentence")
            continue
        if len(m) > MAX_LEN:
            errors.append(f"{sid} {name}: {len(m)} characters (max {MAX_LEN})")
        if total is not None and str(total) not in m:
            errors.append(f"{sid} {name}: the total {total} is not in the sentence")
        rows.append((name, total, m, len(m)))
    for e in errors:
        print("ERROR", e)
    if errors:
        raise SystemExit(1)
    for name, total, m, n in rows:
        print(f"  {name}  {total}  ({n}) {m}")
    if a.check:
        return
    out = out_dir(folder)
    csv_path = out / "משפטי סיכום.csv"
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["שם", "ציון", "משפט סיכום", "תווים"])
        w.writerows(rows)
    txt_path = out / "משפטי סיכום.txt"
    txt_path.write_text("\n".join(f"{name} ({total}): {m}" for name, total, m, _ in rows) + "\n", encoding="utf-8")
    print(f"wrote {csv_path.relative_to(folder)} and {txt_path.relative_to(folder)}")


if __name__ == "__main__":
    main()
