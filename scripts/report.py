"""Class reports: the grade summary (PDF + CSV for Excel) and the answer key as a PDF.

    python3 report.py "<exam folder>" summary     -> בדיקה/סיכום ציונים.pdf + סיכום ציונים.csv

The summary is for the teacher only: besides the class tables it has one card per student with the AI estimate
(score, evidence, talk questions), the items for the teacher to check, and the follow-up plan
(a short talk, a correction quiz that earns back some points, practice, what to find out). The students' marked PDFs leave these out.
    python3 report.py "<exam folder>" key         -> בדיקה/מחוון.pdf (from נתונים/key.json)
"""
import argparse
import csv
import math
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from annotate import ai_level, ai_score  # noqa: E402
from common import (CREDIT_CSS, FONTS, bidi, credit_line, credit_mark, credit_stamp, data_dir, esc, fmt,  # noqa: E402
                    html_to_pdf, load_json, out_dir)

CSS = """
@page { size: A4; margin: 12mm 12mm 12mm 12mm; }
* { box-sizing: border-box; }
html, body { margin: 0; background: #fff; }
body { font-family: Heebo, Arial, sans-serif; direction: rtl; font-size: 10pt; line-height: 1.45; color: #1c1b1f; }
h1 { font-size: 18pt; color: #2a1650; margin: 0 0 1mm; }
h2 { font-size: 12.5pt; color: #2a1650; margin: 5mm 0 1.5mm; }
.sub { color: #555; margin-bottom: 3mm; }
.stats { display: flex; gap: 3mm; flex-wrap: wrap; margin: 2mm 0; }
.stat { border: 1px solid #ddd3ee; border-radius: 2.5mm; padding: 2mm 4mm; text-align: center; min-width: 24mm; }
.stat b { display: block; font-size: 16pt; color: #2a1650; }
table { width: 100%; border-collapse: collapse; font-size: 9.4pt; }
th, td { border: 1px solid #ddd3ee; padding: 1.2mm 1.8mm; text-align: right; vertical-align: top; }
th { background: #f3eefb; color: #2a1650; }
td.c { text-align: center; white-space: nowrap; }
.num { direction: ltr; unicode-bidi: isolate; display: inline-block; white-space: nowrap; }
.hi { color: #c62828; font-weight: 700; }
.mid { color: #b26a00; font-weight: 700; }
.bars { display: flex; gap: 2mm; align-items: flex-end; height: 32mm; margin: 2mm 0 1mm; direction: rtl; }
.bars div { flex: 1; background: #b9a3e6; border-radius: 1.5mm 1.5mm 0 0; position: relative; min-height: 1mm; }
.bars span { position: absolute; top: -5mm; left: 0; right: 0; text-align: center; font-weight: 700; }
.blab { display: flex; gap: 2mm; direction: rtl; }
.blab div { flex: 1; text-align: center; font-size: 8.8pt; color: #555; }
.q { break-inside: avoid; border: 1px solid #ddd3ee; border-radius: 2.5mm; padding: 2.5mm 4mm; margin: 3mm 0; }
.part { margin: 1.5mm 0; padding-right: 3mm; border-right: 3px solid #b9a3e6; }
.small { font-size: 8.8pt; color: #666; }
.card { break-inside: avoid; border: 1.5px solid #4a2a7f; border-radius: 3mm; padding: 3mm 4mm; margin: 3mm 0; }
.card h3 { font-size: 12pt; margin: 0 0 1mm; color: #2a1650; }
.bar { height: 3.5mm; background: linear-gradient(90deg, #2e7d32, #f9a825, #c62828); border-radius: 2mm; position: relative; margin: 1.5mm 0 1mm; direction: ltr; }
.bar i { position: absolute; top: -1.3mm; width: 1.2mm; height: 6mm; background: #1c1b1f; border-radius: 1mm; }
.cols { display: grid; grid-template-columns: 1fr 1fr; gap: 4mm; margin-top: 1.5mm; }
.cols h4, .card h4 { font-size: 10pt; margin: 1.5mm 0 .5mm; }
.cols ul, .card ul, .card ol { margin: 0; padding-right: 5mm; }
.flags { background: #fff6e0; border-radius: 2mm; padding: 1.5mm 3mm; margin-top: 2mm; }
.teacher { break-before: page; }
ol.heb { list-style-type: hebrew; }
.follow { background: #eef5ff; border-radius: 2mm; padding: 1.5mm 3mm; margin-top: 2mm; }
.follow h4.fh { font-size: 10.5pt; color: #1d3f72; margin-top: .5mm; }
.follow .f { direction: ltr; unicode-bidi: isolate; text-align: right; font-family: "Courier New", monospace; }
.follow ol ol { margin: .5mm 0; }
"""

MODES = {"full_work": "התשובה הסופית וגם דרך החישוב, כל שלב",
         "answer_first": "קודם התשובה: נכונה מקבלת ניקוד מלא, הדרך קובעת ניקוד חלקי לתשובה שגויה",
         "final_answer": "רק התשובה הסופית: נכון או לא נכון"}

BUCKETS = [(0, 54, "0-54"), (55, 64, "55-64"), (65, 74, "65-74"), (75, 84, "75-84"), (85, 100, "85-100")]


def students(folder):
    files = load_json(data_dir(folder) / "files.json")
    out = []
    for s in files["students"]:
        p = data_dir(folder) / f"{s['id']}.json"
        if p.exists():
            st = load_json(p)
            st.setdefault("id", s["id"])
            out.append(st)
        else:
            out.append({"id": s["id"], "student": s["name"] or s["label"], "missing": True})
    return out


def solution_lines(e):
    """A solution line that starts with "f:" is a formula, printed left to right."""
    return "".join(f"<div class='f'>{esc(x[2:].strip())}</div>" if x.startswith("f:") else f"<div>{bidi(x)}</div>"
                   for x in e.get("solution", []))


def exercise_html(e, with_solution=False):
    parts = "".join(f"<li>{bidi(p)}</li>" for p in e.get("parts", []))
    sol = f"<div class='small'><b>פתרון:</b>{solution_lines(e)}</div>" if with_solution and e.get("solution") else ""
    sub = f'<ol class="heb">{parts}</ol>' if parts else ""
    return f"<li><b>{bidi(e.get('topic', ''))}</b>: {bidi(e['q'])}{sub}{sol}</li>"


def followup_html(s, lst):
    """The teacher's plan with this student: a short talk, a correction quiz that earns back some points,
    practice topics and what to find out (student JSON "followup", references/schemas.md)."""
    f = s.get("followup") or {}
    out = []
    talk = f.get("talk") or {}
    if talk.get("questions"):
        intro = f"<div>{bidi(talk['intro'])}</div>" if talk.get("intro") else ""
        out.append(f"<h4>שיחה קצרה ממוקדת (כ-10 דקות)</h4>{intro}<ol>{lst(talk['questions'])}</ol>")
    retry = f.get("retry") or {}
    items = retry.get("items") or []
    if items:
        pts = sum(float(i.get("points", 0)) for i in items)
        counted = s.get("counted") or [q["q"] for q in s["questions"]]
        raw = sum(float(q["score"]) for q in s["questions"] if q["q"] in counted)
        after = min(100, math.floor(raw + pts + 0.5 + 1e-6))
        rows = "".join(f"<li><b>{bidi(i['part'])}</b> (עד <span class='num'>{fmt(i['points'])}</span> נק׳): {bidi(i['task'])}</li>"
                       for i in items)
        intro = f"<div>{bidi(retry['intro'])}</div>" if retry.get("intro") else ""
        out.append(f"<h4>שאלון תיקון: עד <span class='num'>{fmt(pts)}</span> נקודות "
                   f"(ציון אחרי תיקון מלא: <span class='num'>{after}</span>)</h4>{intro}<ol>{rows}</ol>")
    if f.get("practice"):
        intro = f"<div>{bidi(f['practice_intro'])}</div>" if f.get("practice_intro") else ""
        out.append(f"<h4>תרגול מומלץ</h4>{intro}<ul>{lst(f['practice'])}</ul>")
    exs = f.get("exercises") or []
    if exs:
        out.append(f"<h4>דף תרגול אישי (גם בקובץ המשך עבודה)</h4><ol>{''.join(exercise_html(e, True) for e in exs)}</ol>")
    if f.get("check"):
        out.append(f"<h4>כדאי לברר</h4><ul>{lst(f['check'])}</ul>")
    return f"<div class='follow'><h4 class='fh'>המשך עבודה עם התלמיד/ה</h4>{''.join(out)}</div>" if out else ""


def summary(folder):
    sts = students(folder)
    graded = [s for s in sts if not s.get("missing")]
    if not graded:
        raise SystemExit("no graded students yet (בדיקה/נתונים/s01.json ...)")
    key = load_json(data_dir(folder) / "key.json") if (data_dir(folder) / "key.json").exists() else {}
    qnums = sorted({q["q"] for s in graded for q in s["questions"]})
    scores = [float(s["total"]) for s in graded]

    # CSV for Excel (UTF-8 with BOM so Hebrew opens correctly)
    csv_path = out_dir(folder) / "סיכום ציונים.csv"
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["מס'", "שם", "ציון"] + [f"שאלה {q}" for q in qnums] + ["שאלות שנספרו", "חשד AI (0-100)", "רמת חשד", "הורדות עיקריות"])
        for i, s in enumerate(sts, 1):
            if s.get("missing"):
                w.writerow([i, s["student"], "לא נבדק"])
                continue
            byq = {q["q"]: q for q in s["questions"]}
            top = sorted(((m["points"], m["reason"]) for q in s["questions"] for p in q.get("parts", [])
                          for m in p.get("marks", []) if m.get("kind", "deduct") == "deduct"))[:3]
            w.writerow([i, s.get("student") or s.get("label") or s["id"], s["total"]]
                       + [fmt(byq[q]["score"]) if q in byq else "" for q in qnums]
                       + [" ".join(str(c) for c in (s.get("counted") or [])), ("" if ai_score(s) is None else ai_score(s)), ai_level(ai_score(s)),
                          "; ".join(f"{fmt(p)} {r}" for p, r in top)])

    # common deductions across the class
    reasons = Counter()
    lost = defaultdict(float)
    for s in graded:
        for q in s["questions"]:
            if q["q"] not in (s.get("counted") or [x["q"] for x in s["questions"]]):
                continue
            for p in q.get("parts", []):
                for m in p.get("marks", []):
                    if m.get("kind", "deduct") == "deduct":
                        k = f"שאלה {q['q']}{p['part']}: {m['reason']}"
                        reasons[k] += 1
                        lost[k] += float(m["points"])
    common = "".join(f"<tr><td>{bidi(k)}</td><td class='c'>{n}</td><td class='c'><span class='num'>{fmt(lost[k] / n)}</span></td></tr>"
                     for k, n in reasons.most_common(12))

    counts = [sum(1 for v in scores if lo <= v <= hi) for lo, hi, _ in BUCKETS]
    mx = max(counts) or 1
    bars = "".join(f'<div style="height:{max(3, 100 * c / mx):.0f}%"><span>{c}</span></div>' for c in counts)
    blab = "".join(f"<div>{lab}</div>" for _, _, lab in BUCKETS)

    rows = []
    for i, s in enumerate(sts, 1):
        if s.get("missing"):
            rows.append(f"<tr><td class='c'>{i}</td><td>{esc(s['student'])}</td><td class='c' colspan='{len(qnums) + 2}'>לא נבדק</td></tr>")
            continue
        byq = {q["q"]: q for q in s["questions"]}
        counted = s.get("counted") or list(byq)
        ai = None if ai_score(s) is None else int(round(ai_score(s)))
        cls = "" if ai is None else "hi" if ai > 60 else ("mid" if ai > 40 else "")
        ai_cell = "לא נבדק" if ai is None else f"<span class='num'>{ai}</span> ({ai_level(ai)})"
        cells = "".join(f"<td class='c'>{fmt(byq[q]['score']) if q in byq else ''}{'' if q not in byq or q in counted else '*'}</td>"
                        for q in qnums)
        rows.append(f"<tr><td class='c'>{i}</td><td>{esc(s.get('student') or s.get('label') or s['id'])}</td>"
                    f"<td class='c'><b>{esc(s['total'])}</b></td>{cells}<td class='c {cls}'>{ai_cell}</td></tr>")
    flagged = [s for s in graded if (ai_score(s) or 0) > 40]
    flagged_html = "".join(f"<li><b>{esc(s.get('student') or s['id'])}</b>: <span class='num'>{int(round(s['ai']['score']))} / 100</span>. "
                           f"{bidi(s['ai'].get('summary', ''))}</li>" for s in flagged) or "<li>אין תלמידים עם חשד מעל 40.</li>"
    similar = [s for s in graded if s.get("similar_to")]
    names = {s["id"]: s.get("student") or s["id"] for s in graded}
    similar_html = ("<h2>דמיון חריג בין תלמידים</h2><ul>" + "".join(
        f"<li><b>{esc(s.get('student') or s['id'])}</b> דומה ל: "
        f"{esc(', '.join(names.get(i, i) for i in s['similar_to']))}</li>" for s in similar)
        + "</ul>") if similar else ""

    lst = lambda xs: "".join(f"<li>{bidi(x)}</li>" for x in xs) or "<li>-</li>"
    cards = []
    for s in graded:
        ai = s.get("ai") or {}
        sc = None if ai_score(s) is None else int(round(ai_score(s)))
        talk = (f"<h4>שאלות לשיחה קצרה עם התלמיד/ה</h4><ol>{lst(ai['questions'])}</ol>") if ai.get("questions") else ""
        flags = (f"<div class='flags'><h4>לבדיקת המורה</h4><ul>{lst(s['flags'])}</ul></div>") if s.get("flags") else ""
        flags += followup_html(s, lst)
        if sc is None:      # the teacher did not ask for the AI check for this student
            ai_html = "<div><b>חשד לשימוש בבינה מלאכותית: לא נבדק</b></div>"
        else:
            ai_html = f"""<div><b>חשד לשימוש בבינה מלאכותית: <span class="num">{sc} / 100</span> ({ai_level(sc)})</b></div>
  <div class="bar"><i style="left:calc({sc}% - .6mm)"></i></div>
  <div>{bidi(ai.get('summary', ''))}</div>
  <div class="cols"><div><h4>סימנים לעבודה עצמית</h4><ul>{lst(ai.get('human_signs', []))}</ul></div>
    <div><h4>סימנים לשימוש ב-AI</h4><ul>{lst(ai.get('ai_signs', []))}</ul></div></div>"""
        cards.append(f"""<div class="card"><h3>{esc(s.get('student') or s.get('label') or s['id'])} · ציון {esc(s['total'])}</h3>
  {ai_html}{talk}{flags}</div>""")
    teacher_html = (f'<div class="teacher"><h2>פירוט לכל תלמיד (למורה בלבד)</h2>'
                    f'<div class="small">הערכת החשד לשימוש ב-AI והנקודות לבדיקה לא מופיעות בקובצי הבדיקה של התלמידים, '
                    f'כדי שאפשר יהיה לשלוח אותם לתלמידים.</div>{"".join(cards)}</div>')

    title = key.get("title", "")
    body = f"""<h1>סיכום ציונים{(": " + esc(title)) if title else ""}</h1>
<div class="sub">למורה בלבד. נבדקו {len(graded)} מתוך {len(sts)} מבחנים. הדפים המסומנים של כל תלמיד נמצאים באותה תיקייה, ואפשר לשלוח אותם לתלמידים.</div>
<div class="stats"><div class="stat"><b>{fmt(statistics.mean(scores))}</b>ממוצע</div>
<div class="stat"><b>{fmt(statistics.median(scores))}</b>חציון</div><div class="stat"><b>{fmt(max(scores))}</b>הגבוה</div>
<div class="stat"><b>{fmt(min(scores))}</b>הנמוך</div><div class="stat"><b>{sum(1 for v in scores if v >= 55)}</b>עברו (55+)</div></div>
<h2>התפלגות</h2><div class="bars">{bars}</div><div class="blab">{blab}</div>
<h2>ציונים</h2><table><tr><th>מס'</th><th>שם</th><th>ציון</th>{"".join(f"<th>שאלה {q}</th>" for q in qnums)}<th>חשד AI</th></tr>{"".join(rows)}</table>
<div class="small">* שאלה שנענתה ולא נספרה בציון (נענו יותר שאלות מהנדרש).</div>
<h2>הטעויות הנפוצות בכיתה</h2><table><tr><th>סעיף והסיבה</th><th>תלמידים</th><th>הורדה ממוצעת</th></tr>{common or "<tr><td colspan='3'>אין</td></tr>"}</table>
<h2>חשד לשימוש בבינה מלאכותית</h2><ul>{flagged_html}</ul>
<div class="small">ציון החשד (0-100, 100 = כמעט בוודאות AI) הוא הערכה לפי דרך הפתרון והכתיבה, ולא הוכחה. לבירור: שיחה קצרה עם התלמיד/ה על הצעדים שלו/ה.</div>
{similar_html}
{teacher_html}
{credit_line()}"""
    pdf = out_dir(folder) / "סיכום ציונים.pdf"
    html_to_pdf(f'<!doctype html><html lang="he"><head><meta charset="utf-8"><title>סיכום ציונים</title>{FONTS}'
                f'<style>{CSS}{CREDIT_CSS} body {{ position: relative; }} h1, .sub {{ padding-left: 32mm; }}</style></head>'
                f'<body>{credit_stamp()}{body}</body></html>', data_dir(folder) / "summary.html", pdf)
    print(f"wrote {pdf.relative_to(folder)} and {csv_path.relative_to(folder)}")


def key_pdf(folder):
    key = load_json(data_dir(folder) / "key.json")
    qs = []
    for q in key["questions"]:
        parts = []
        for p in q.get("parts", []):
            ded = "".join(f"<li><span class='num'>{esc(fmt(d['points']))}</span> {bidi(d['reason'])}</li>" for d in p.get("common_deductions", []))
            parts.append(f"""<div class="part"><b>סעיף {esc(p['part'])}</b> ({fmt(p['max'])} נק'): {bidi(p.get('answer', ''))}
  {f"<div>מתחילים מהנוסחה: {bidi(p['start_formula'])}</div>" if p.get('start_formula') else ""}
  {f"<div>דרך: {bidi(p['method'])}</div>" if p.get('method') else ""}
  {f"<div>לניקוד מלא: {bidi(p['full_credit'])}</div>" if p.get('full_credit') else ""}
  {f"<div class='small'>הורדות אופייניות:<ul>{ded}</ul></div>" if ded else ""}</div>""")
        topic = f" · {bidi(q['topic'])}" if q.get("topic") else ""
        qs.append(f'<div class="q"><h2 style="margin-top:0">שאלה {esc(q["q"])}{topic} ({fmt(q["max"])} נק\')</h2>{"".join(parts)}</div>')
    pol = key.get("policy", {})
    notes = "".join(f"<li>{bidi(n)}</li>" for n in key.get("notes", []))
    rules = [(r.get("case", ""), r.get("deduct", "")) for r in pol.get("rules", [])]
    mode = MODES.get(pol.get("grading_mode"))
    if mode:
        rules.insert(0, ("מה נבדק", mode))
    extra = {"best": "נספרות השאלות הטובות ביותר", "first": "נספרות השאלות הראשונות לפי הסדר"}.get(pol.get("extra_questions"))
    if extra:
        rules.append(("תלמיד שענה על יותר שאלות מהנדרש", extra))
    rules_html = ("<h2>כללי הורדת הניקוד</h2><table><tr><th>מצב</th><th>הורדה</th></tr>"
                  + "".join(f"<tr><td>{bidi(c)}</td><td>{bidi(d)}</td></tr>" for c, d in rules) + "</table>") if rules else ""
    body = f"""<h1>מחוון{(": " + esc(key.get('title'))) if key.get('title') else ""}</h1>
<div class="sub">המחוון שלפיו נבדקו המבחנים. {bidi(pol.get('summary', ''))}</div>
{rules_html}{f"<ul>{notes}</ul>" if notes else ""}{"".join(qs)}"""
    pdf = out_dir(folder) / "מחוון.pdf"
    html_to_pdf(f'<!doctype html><html lang="he"><head><meta charset="utf-8"><title>מחוון</title>{FONTS}'
                f'<style>{CSS}</style></head><body>{credit_mark()}{body}</body></html>', data_dir(folder) / "key.html", pdf)
    print(f"wrote {pdf.relative_to(folder)}")


FOLLOW_CSS = """
.box { border: 1px solid #c9d8f0; border-radius: 2.5mm; padding: 2.5mm 4mm; margin: 3mm 0; break-inside: avoid; }
.box h2 { margin-top: 0; }
.lines { height: 14mm; border-bottom: 1px dotted #9aa; margin: 1mm 0 2.5mm; }
.ex { margin: 2.5mm 0; break-inside: avoid; }
.ex ol { margin: 1mm 0; padding-right: 6mm; }
.f { direction: ltr; unicode-bidi: isolate; text-align: right; font-family: "Courier New", monospace; margin: .5mm 0; }
.sol { break-before: page; }
"""


def followup_pdf(folder, ids=None):
    """One sheet per student for the teacher's meeting with the student: the talk questions, the correction quiz
    with its points, practice exercises, what to find out, and the solutions to the exercises on the last page.
    Built from the student JSON "followup" (references/schemas.md). Output: בדיקה/המשך עבודה - <name>.pdf"""
    key = load_json(data_dir(folder) / "key.json") if (data_dir(folder) / "key.json").exists() else {}
    lst = lambda xs: "".join(f"<li>{bidi(x)}</li>" for x in xs)
    done = 0
    for s in students(folder):
        if s.get("missing") or not s.get("followup") or (ids and s["id"] not in ids):
            continue
        f, name = s["followup"], s.get("student") or s.get("label") or s["id"]
        out = []
        talk = f.get("talk") or {}
        if talk.get("questions"):
            qs = "".join(f"<li>{bidi(q)}<div class='lines'></div></li>" for q in talk["questions"])
            intro = f"<div>{bidi(talk['intro'])}</div>" if talk.get("intro") else ""
            out.append(f"<div class='box'><h2>שיחה קצרה</h2>{intro}<ol>{qs}</ol></div>")
        retry = f.get("retry") or {}
        if retry.get("items"):
            pts = sum(float(i.get("points", 0)) for i in retry["items"])
            counted = s.get("counted") or [q["q"] for q in s["questions"]]
            raw = sum(float(q["score"]) for q in s["questions"] if q["q"] in counted)
            after = min(100, math.floor(raw + pts + 0.5 + 1e-6))
            items = "".join(f"<li><b>{bidi(i['part'])}</b> (עד <span class='num'>{fmt(i['points'])}</span> נק׳): {bidi(i['task'])}</li>"
                            for i in retry["items"])
            out.append(f"<div class='box'><h2>שאלון תיקון: עד <span class='num'>{fmt(pts)}</span> נקודות</h2>"
                       f"<div>{bidi(retry.get('intro', ''))} הציון אחרי תיקון מלא: <span class='num'>{after}</span>.</div><ol>{items}</ol></div>")
        exs = f.get("exercises") or []
        if exs or f.get("practice"):
            sub = lambda e: f"<ol class='heb'>{lst(e['parts'])}</ol>" if e.get("parts") else ""
            body = "".join(f"<div class='ex'><b>תרגיל {n}: {bidi(e.get('topic', ''))}</b><div>{bidi(e['q'])}</div>{sub(e)}</div>"
                           for n, e in enumerate(exs, 1)) or f"<ul>{lst(f['practice'])}</ul>"
            intro = f"<div>{bidi(f['practice_intro'])}</div>" if f.get("practice_intro") else ""
            out.append(f"<div class='box'><h2>תרגול</h2>{intro}{body}</div>")
        if f.get("check"):
            out.append(f"<div class='box'><h2>לבירור</h2><ul>{lst(f['check'])}</ul></div>")
        sols = "".join(f"<div class='ex'><b>תרגיל {n}</b>{solution_lines(e)}</div>" for n, e in enumerate(exs, 1) if e.get("solution"))
        sol_html = f"<div class='sol'><h1>פתרונות לתרגול</h1>{sols}</div>" if sols else ""
        title = key.get("title", "")
        body = (f"<h1>המשך עבודה: {esc(name)}</h1><div class='sub'>ציון במבחן: <span class='num'>{esc(s['total'])}</span>"
                f"{(' · ' + esc(title)) if title else ''}. דף לפגישה עם התלמיד/ה.</div>{''.join(out)}{sol_html}")
        pdf = out_dir(folder) / f"המשך עבודה - {name}.pdf"
        html_to_pdf(f'<!doctype html><html lang="he"><head><meta charset="utf-8"><title>המשך עבודה</title>{FONTS}'
                    f'<style>{CSS}{FOLLOW_CSS}</style></head><body>{credit_mark()}{body}</body></html>', data_dir(folder) / f"followup-{s['id']}.html", pdf)
        print(f"wrote {pdf.relative_to(folder)}")
        done += 1
    if not done:
        print("no student with a followup plan" + (f" among {', '.join(ids)}" if ids else ""))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("what", choices=["summary", "key", "followup"])
    ap.add_argument("ids", nargs="*", help="for followup: student ids (default: every student with a plan)")
    a = ap.parse_args()
    folder = Path(a.folder).resolve()
    if a.what == "summary":
        summary(folder)
    elif a.what == "key":
        key_pdf(folder)
    else:
        followup_pdf(folder, a.ids)


if __name__ == "__main__":
    main()
