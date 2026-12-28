// Fails if there is any Chinese, Japanese or Korean text in the project: in file contents, file names, names inside the
// car models, or commit messages. Escaped characters count as well. Pictures and fonts cannot be checked this way.
//   node tools/english.mjs [folder]
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const root = path.resolve(process.argv[2] ?? path.join(path.dirname(fileURLToPath(import.meta.url)), '..'));
const SKIP = /^(\.git|\.work|node_modules|dist)$|(^|\/)__pycache__$/;
const SCRIPT = /\p{Script=Han}|\p{Script=Hiragana}|\p{Script=Katakana}|\p{Script=Hangul}|\p{Script=Bopomofo}/u;
// Punctuation and full-width letters of these scripts
const wide = (c) => (c >= 0x3000 && c <= 0x303f) || (c >= 0xff00 && c <= 0xffef);
const foreign = (text) => [...text].some((c) => SCRIPT.test(c) || wide(c.codePointAt(0)));

const char = (n) => (n <= 0x10ffff ? String.fromCodePoint(n) : '');
function decode(line) {
  return line
    .replace(/\\u\{([0-9a-f]{4,6})\}|\\u([0-9a-f]{4})|&#x([0-9a-f]{4,6});/gi, (_, a, b, c) =>
      char(parseInt(a ?? b ?? c, 16)),
    )
    .replace(/&#(\d{4,7});/g, (_, n) => char(+n))
    .replace(/(?:%[89a-f][0-9a-f])+/gi, (s) => Buffer.from(s.replaceAll('%', ''), 'hex').toString());
}

const git = (...args) =>
  execFileSync('git', ['-C', root, ...args], { maxBuffer: 1 << 28, stdio: ['ignore', 'pipe', 'ignore'] });
function listed() {
  // In a clone, what git knows about; in an unpacked download, everything in the folder
  try {
    if (fs.existsSync(path.join(root, '.git')))
      return git('ls-files', '-z', '--cached', '--others', '--exclude-standard').toString().split('\0').filter(Boolean);
  } catch {
    // no git on this computer
  }
  const walk = (dir) =>
    fs.readdirSync(path.join(root, dir), { withFileTypes: true }).flatMap((e) => {
      const name = path.posix.join(dir, e.name);
      return SKIP.test(name) ? [] : e.isDirectory() ? walk(name) : [name];
    });
  return walk('');
}

const found = [];
const look = (where, text) =>
  text.split('\n').forEach((line, i) => {
    if (foreign(line) || foreign(decode(line))) found.push(`${where}:${i + 1}  ${line.trim().slice(0, 100)}`);
  });

const files = listed().filter((f) => fs.existsSync(path.join(root, f)));
let unread = 0;
for (const f of files) {
  if (foreign(f)) found.push(`${f}  (file name)`);
  const raw = fs.readFileSync(path.join(root, f));
  if (raw.subarray(0, 4).toString() === 'glTF') look(f, raw.subarray(20, 20 + raw.readUInt32LE(12)).toString());
  else if (raw.subarray(0, 8000).includes(0)) unread++;
  else look(f, raw.toString());
}

let commits = [];
try {
  if (fs.existsSync(path.join(root, '.git'))) commits = git('log', '--format=%h %an%n%B%x00').toString().split('\0');
} catch {
  // no git on this computer
}
commits = commits.map((c) => c.trim()).filter(Boolean);
for (const c of commits) look(`commit ${c.split(' ')[0]}`, c);

const checked = `${files.length} files${commits.length ? ` and ${commits.length} commits` : ''}`;
if (found.length) {
  console.error(`${found.join('\n')}\n\nNot in English: ${found.length} places, ${checked} checked`);
  process.exit(1);
}
console.log(`English only: ${checked} checked (${unread} pictures, fonts and data files skipped)`);
