/**
 * tools/bump-version.cjs
 * קידום גרסה ורישום ב-CHANGELOG (ללא package.json — הסקיל הוא Python)
 * שימוש: ./ver.sh [patch|minor|major|X.Y.Z] "הערת שחרור"
 */
const fs = require('fs');
const path = require('path');

const rootDir = path.resolve(__dirname, '..');
const versionJsonPath = path.join(rootDir, 'version.json');
const changelogPath = path.join(rootDir, 'CHANGELOG.md');
const TITLE = '# יומן גרסאות (CHANGELOG) - exam-check-for-teachers';

let currentVersion = '1.0.0';
if (fs.existsSync(versionJsonPath)) {
  try { currentVersion = JSON.parse(fs.readFileSync(versionJsonPath, 'utf8')).version || currentVersion; } catch (e) {}
}

const args = process.argv.slice(2);
let bump = 'patch';
let note = '';
if (args.length) {
  const first = args[0].trim();
  if (['patch', 'minor', 'major'].includes(first.toLowerCase()) || /^\d+\.\d+\.\d+/.test(first)) {
    bump = first.toLowerCase();
    note = args.slice(1).join(' ').trim();
  } else {
    note = args.join(' ').trim();
  }
}

let newVersion;
if (/^\d+\.\d+\.\d+/.test(bump)) {
  newVersion = bump;
} else {
  const p = currentVersion.split('.').map((x) => parseInt(x, 10) || 0);
  while (p.length < 3) p.push(0);
  if (bump === 'major') { p[0]++; p[1] = 0; p[2] = 0; }
  else if (bump === 'minor') { p[1]++; p[2] = 0; }
  else { p[2]++; }
  newVersion = p.join('.');
}

const now = new Date();
const pad = (n) => String(n).padStart(2, '0');
const buildTime = `${pad(now.getDate())}/${pad(now.getMonth() + 1)}/${now.getFullYear()}, ${pad(now.getHours())}:${pad(now.getMinutes())}`;

fs.writeFileSync(versionJsonPath, JSON.stringify({ version: newVersion, buildTime, note }, null, 2) + '\n', 'utf8');

const entry = `\n## [v${newVersion}] - ${buildTime}\n${note ? '- ' + note : '- עדכון ושיפורים שוטפים'}\n`;
let log = fs.existsSync(changelogPath) ? fs.readFileSync(changelogPath, 'utf8') : TITLE + '\n';
const lines = log.split('\n');
const t = lines.findIndex((l) => l.startsWith('# '));
if (t === -1) log = TITLE + '\n' + entry + '\n' + log;
else { lines.splice(t + 1, 0, entry); log = lines.join('\n'); }
fs.writeFileSync(changelogPath, log, 'utf8');

console.log('----------------------------------------------------');
console.log('🚀 קידום גרסה (exam-check-for-teachers)');
console.log(`   גרסה קודמת: v${currentVersion}`);
console.log(`   גרסה חדשה:  v${newVersion}`);
console.log(`   תאריך:      ${buildTime}`);
if (note) console.log(`   הערה:       ${note}`);
console.log('✅ version.json ו-CHANGELOG.md עודכנו');
console.log('----------------------------------------------------');
