#!/bin/bash
# בדיקות לפני העברה לייצור. מורץ אוטומטית על ידי push הגלובלי (~/.zshrc) לפני ver/commit/push.
# אפשר גם ידנית: ./check.sh
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

RED=$'\e[31m'; GREEN=$'\e[32m'; YELLOW=$'\e[33m'; NC=$'\e[0m'
fail() { echo "${RED}❌ $1${NC}"; exit 1; }
ok()   { echo "${GREEN}✓${NC} $1"; }

echo "=== בדיקות לפני העברה לייצור ==="

# 1. ענף ו-remote
BRANCH=$(git rev-parse --abbrev-ref HEAD)
[ "$BRANCH" = "main" ] || fail "את/ה על הענף '$BRANCH' ולא על main"
ok "ענף main"

# 2. כל קבצי הפייתון מתקמפלים
PYFILES=$(git ls-files -co --exclude-standard '*.py')
IFS=$'\n' read -r -d '' -a PYARR <<< "$PYFILES" || true
python3 - "${PYARR[@]}" <<'PY' || fail "שגיאת תחביר בקובץ פייתון"
import sys, ast
bad = 0
for f in sys.argv[1:]:
    try:
        ast.parse(open(f, encoding="utf-8").read(), f)
    except SyntaxError as e:
        print(f"  {f}:{e.lineno}: {e.msg}"); bad += 1
sys.exit(1 if bad else 0)
PY
ok "קבצי Python תקינים (${#PYARR[@]})"

# 3. ה-imports בין הסקריפטים נטענים
( cd scripts && python3 -c "import common, annotate, report" ) >/dev/null 2>&1 || fail "טעינת המודולים ב-scripts נכשלה (python3 -c 'import common, annotate, report')"
ok "מודולי scripts נטענים"

# 4. SKILL.md עם frontmatter תקין
head -1 SKILL.md | grep -qx -- '---' || fail "SKILL.md לא מתחיל ב-frontmatter"
sed -n '2,10p' SKILL.md | grep -q '^name: exam-check-for-teachers' || fail "חסר name ב-SKILL.md"
sed -n '2,10p' SKILL.md | grep -q '^description: ' || fail "חסר description ב-SKILL.md"
ok "SKILL.md תקין"

# 5. אין נתוני תלמידים / קבצים כבדים בין הקבצים שייכנסו
ADDED=$(git ls-files -mo --exclude-standard)
LEAK=$(echo "$ADDED" | grep -iE '\.(pdf|png|jpe?g|heic|heif|webp|tiff?|bmp|csv|xlsx|docx|zip)$' || true)
[ -z "$LEAK" ] || fail "קבצים שעלולים להכיל נתוני תלמידים:
$LEAK"
while IFS= read -r f; do
  [ -n "$f" ] && [ -f "$f" ] && [ "$(wc -c <"$f")" -gt 2000000 ] && fail "קובץ גדול מ-2MB: $f"
done <<< "$ADDED"
ok "אין נתוני תלמידים או קבצים כבדים"

echo "${GREEN}✅ כל הבדיקות עברו${NC}"
