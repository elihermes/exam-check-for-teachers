"""The whole exam over all its columns (טור א, טור ב ...): one gradebook table and one teacher summary.

    python3 combine.py "<exam folder>"

The exam folder holds one sub-folder per column, each a normal exam folder of its own (exam, key, פתרונות/,
בדיקה/) graded with the other scripts:

    <exam folder>/
    ├── טור א/   מבחן.pdf, מחוון.pdf, פתרונות/, בדיקה/
    ├── טור ב/   ...
    └── בדיקה/   written here: the whole exam

Writes to <exam folder>/בדיקה/:
  ציונים למשוב.csv        name, column, score and summary sentence for every student: the table to paste into the
                          gradebook (משוב). The sentences come from each column's נתונים/messages.json.
  סיכום המבחן.pdf         teacher only: statistics for the whole exam and per column, the distribution, one table
                          of all students (score, AI estimate, main deductions, sentence) and the common mistakes
                          per column. The per-student cards stay in each column's סיכום ציונים.pdf.
  סיכום המבחן.csv         the same student table for Excel.
Nothing in the column folders changes.
"""
import argparse
import csv
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from annotate import ai_level, ai_score  # noqa: E402
from common import (CREDIT_CSS, FONTS, OUT_DIR, bidi, credit_line, credit_stamp, esc, fmt, html_to_pdf,  # noqa: E402
                    load_json)
from report import BUCKETS, CSS, students  # noqa: E402

COLUMN_RX = re.compile(r"^(?:טור|גרסה|נוסח|column|version)\b", re.I)


def column_folders(folder):
    return sorted([d for d in Path(folder).iterdir() if d.is_dir() and COLUMN_RX.search(d.name)],
                  key=lambda d: d.name)


def main_deductions(st, n=2):
    ded = [(m["points"], f"{q['q']}{p['part']}: {m['reason']}") for q in st.get("questions", [])
           for p in q.get("parts", []) for m in p.get("marks", []) if m.get("kind", "deduct") == "deduct"]
    return [r for _, r in sorted(ded)[:n]]


def stats_html(scores, label):
    if not scores:
        return f"<div class='small'>{bidi(label)}: עוד לא נבדקו תלמידים.</div>"
    avg = sum(scores) / len(scores)
    return (f"<div class='stats'><div class='stat'><b>{len(scores)}</b>{bidi(label)}: נבדקו</div>"
            f"<div class='stat'><b>{fmt(avg)}</b>ממוצע</div><div class='stat'><b>{fmt(statistics.median(scores))}</b>חציון</div>"
            f"<div class='stat'><b>{fmt(max(scores))}</b>הגבוה</div><div class='stat'><b>{fmt(min(scores))}</b>הנמוך</div></div>")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    folder = Path(ap.parse_args().folder).resolve()
    cols = column_folders(folder)
    if not cols:
        raise SystemExit(f"no column folders (טור א, טור ב ...) in {folder}")
    rows, waiting, by_col = [], [], {}
    for c in cols:
        data = c / OUT_DIR / "נתונים"
        by_col[c.name] = []
        if not (data / "files.json").exists():
            waiting.append(f"{c.name}: עוד לא נבדק")
            continue
        msgs = load_json(data / "messages.json") if (data / "messages.json").exists() else {}
        for st in students(c):
            name = st.get("student") or st["id"]
            if st.get("missing"):
                waiting.append(f"{c.name}: {name} עוד לא נבדק/ה")
                continue
            rows.append({"name": name, "col": c.name, "total": st["total"], "ai": ai_score(st),
                         "msg": msgs.get(st["id"], ""), "main": main_deductions(st), "st": st})
            by_col[c.name].append(st)
    if not rows:
        raise SystemExit("no graded students in any column yet")
    rows.sort(key=lambda r: (r["name"], r["col"]))
    out = folder / OUT_DIR
    out.mkdir(exist_ok=True)

    gb = out / "ציונים למשוב.csv"
    with open(gb, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["שם", "טור", "ציון", "משפט סיכום"])
        for r in rows:
            w.writerow([r["name"], r["col"], r["total"], r["msg"]])
    full = out / "סיכום המבחן.csv"
    with open(full, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["שם", "טור", "ציון", "חשד AI (0-100)", "רמת חשד", "הורדות עיקריות", "משפט סיכום"])
        for r in rows:
            w.writerow([r["name"], r["col"], r["total"], "" if r["ai"] is None else r["ai"], ai_level(r["ai"]), " | ".join(r["main"]), r["msg"]])

    scores = [float(r["total"]) for r in rows]
    counts = [sum(1 for v in scores if lo <= v <= hi) for lo, hi, _ in BUCKETS]
    mx = max(counts) or 1
    bars = "".join(f'<div style="height:{max(3, 100 * c / mx):.0f}%"><span>{c}</span></div>' for c in counts)
    blab = "".join(f"<div>{lab}</div>" for _, _, lab in BUCKETS)
    per_col = "".join(stats_html([float(s["total"]) for s in by_col[c.name]], c.name) for c in cols)
    table = "".join(
        f"<tr><td>{bidi(r['name'])}</td><td class='c'>{bidi(r['col'])}</td><td class='c'><b>{r['total']}</b></td>"
        + ("<td class='c'>לא נבדק</td>" if r["ai"] is None else
           f"<td class='c'><span class='{'hi' if r['ai'] > 60 else 'mid' if r['ai'] > 40 else ''}'>{r['ai']}</span> "
           f"{bidi(ai_level(r['ai']))}</td>")
        + f"<td>{'<br>'.join(bidi(x) for x in r['main']) or '-'}</td>"
        f"<td>{bidi(r['msg']) or '-'}</td></tr>" for r in rows)
    mistakes = ""
    for c in cols:
        reasons = Counter(f"{q['q']}{p['part']}: {m['reason']}" for st in by_col[c.name] for q in st["questions"]
                          for p in q["parts"] for m in p.get("marks", []) if m.get("kind", "deduct") == "deduct")
        if reasons:
            items = "".join(f"<tr><td>{bidi(k)}</td><td class='c'>{n}</td></tr>" for k, n in reasons.most_common(8))
            mistakes += f"<h3>{bidi(c.name)}</h3><table><tr><th>סעיף והסיבה</th><th>תלמידים</th></tr>{items}</table>"
    flagged = [r for r in rows if (r["ai"] or 0) > 40]
    flagged_html = ("".join(f"<li>{bidi(r['name'])} ({bidi(r['col'])}): {r['ai']} - {bidi(r['st']['ai'].get('summary', ''))}</li>"
                            for r in flagged) or "<li>אין תלמידים עם חשד מעל 40.</li>")
    wait_html = (f"<div class='flags'><b>עוד לא בסיכום:</b><ul>{''.join(f'<li>{bidi(x)}</li>' for x in waiting)}</ul></div>"
                 if waiting else "")
    body = f"""<h1>סיכום המבחן: {bidi(folder.name)}</h1>
<div class="sub">כל הטורים יחד ({', '.join(bidi(c.name) for c in cols)}). למורה בלבד. כרטיס מפורט לכל תלמיד נמצא בסיכום הציונים של כל טור.</div>
{stats_html(scores, "כל המבחן")}
<h2>לפי טור</h2>{per_col}
<h2>התפלגות (כל המבחן)</h2><div class="bars">{bars}</div><div class="blab">{blab}</div>
{wait_html}
<h2>כל התלמידים</h2>
<table><tr><th>שם</th><th>טור</th><th>ציון</th><th>חשד AI</th><th>הורדות עיקריות</th><th>משפט סיכום</th></tr>{table}</table>
<h2>הטעויות הנפוצות לפי טור</h2>{mistakes or "<div class='small'>אין</div>"}
<h2>חשד לשימוש בבינה מלאכותית</h2><ul>{flagged_html}</ul>
<div class="small">ציון החשד (0-100) הוא הערכה לפי דרך הפתרון והכתיבה, ולא הוכחה.</div>
{credit_line()}"""
    pdf = out / "סיכום המבחן.pdf"
    (out / "נתונים").mkdir(exist_ok=True)
    html_to_pdf(f'<!doctype html><html lang="he"><head><meta charset="utf-8"><title>סיכום המבחן</title>{FONTS}'
                f'<style>{CSS}{CREDIT_CSS} body {{ position: relative; }} h1, .sub {{ padding-left: 32mm; }}</style></head>'
                f'<body>{credit_stamp()}{body}</body></html>', out / "נתונים" / "combined.html", pdf)
    print(f"columns: {', '.join(c.name for c in cols)}; students: {len(rows)}")
    for x in waiting:
        print("  waiting:", x)
    print(f"wrote {gb.relative_to(folder)}, {full.relative_to(folder)} and {pdf.relative_to(folder)}")


if __name__ == "__main__":
    main()
