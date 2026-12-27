// Builds the release package:
//   node tools/pack.mjs [--out dist] [--raw]
// Copies only the files the web page needs, shrinks the five GLBs (quantization + meshopt, --raw skips this) and checks
// the publishing limits. Needs the development dependencies (npm install); if they are installed elsewhere, point the
// environment variable PACK_MODULES there.
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { pathToFileURL, fileURLToPath } from 'node:url';
const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const arg = (n, d) => {
  const i = process.argv.indexOf('--' + n);
  return i < 0 ? d : (process.argv[i + 1] ?? true);
};
const OUT = path.resolve(arg('out', path.join(ROOT, 'dist')));
const RAW = process.argv.includes('--raw');
const req = createRequire(path.join(path.resolve(process.env.PACK_MODULES ?? ROOT), 'x.js'));
const load = (n) => import(pathToFileURL(req.resolve(n)));
const walk = (d) =>
  fs
    .readdirSync(d, { withFileTypes: true })
    .flatMap((e) => (e.isDirectory() ? walk(path.join(d, e.name)) : [path.join(d, e.name)]));
const SKIP = /(^|\/)(candidates|bake|__pycache__)(\/|$)|\.(mjs|md|blend|map|py)$/;
const files = [
  'index.html',
  ...['css', 'js', 'vendor', 'assets'].flatMap((d) => walk(path.join(ROOT, d)).map((f) => path.relative(ROOT, f))),
].filter((f) => !SKIP.test(f));
fs.rmSync(OUT, { recursive: true, force: true });
let io, fns, enc;
if (!RAW) {
  const core = await load('@gltf-transform/core');
  const ext = await load('@gltf-transform/extensions');
  const mo = await load('meshoptimizer');
  fns = await load('@gltf-transform/functions');
  enc = mo.MeshoptEncoder;
  await enc.ready;
  await mo.MeshoptDecoder.ready;
  io = new core.NodeIO()
    .registerExtensions(ext.ALL_EXTENSIONS)
    .registerDependencies({ 'meshopt.decoder': mo.MeshoptDecoder, 'meshopt.encoder': enc });
}
let total = 0;
const big = [];
const out = [];
// Some hosts refuse to serve these two file types, so pack them as base64 text (read back in js/core/asset.js)
const TEXT = /\.(glb|bin)$/;
// Hosts do not know what type to serve for a file without an extension
const as = (f) => (/(^|\/)LICENSE$/.test(f) ? f + '.txt' : f);
for (const f of files) {
  const src = path.join(ROOT, f);
  let dst = path.join(OUT, as(f));
  fs.mkdirSync(path.dirname(dst), { recursive: true });
  if (io && f.endsWith('.glb')) {
    const doc = await io.read(src);
    doc.setLogger({ debug() {}, info() {}, warn() {}, error: console.error });
    // Positions use 15 bits: about 0.15 mm of error on a body 5 m long. The lettering on the buttons is raised by only
    // 0.3 mm, so this cannot go lower
    // Normals use 13 bits. Do not use level: 'high': it cuts normals to 8 bits, and as the gloss black hood and the
    // glass are like mirrors, the edges of their reflections would tear into jagged steps (it only saves 2 MB)
    await doc.transform(
      fns.dedup(),
      fns.meshopt({ encoder: enc, level: 'medium', quantizePosition: 15, quantizeNormal: 13 }),
    );
    await io.write(dst, doc);
    console.log(
      `${f}  ${(fs.statSync(src).size / 1048576).toFixed(2)} MB -> ${(fs.statSync(dst).size / 1048576).toFixed(2)} MB`,
    );
  } else fs.copyFileSync(src, dst);
  if (TEXT.test(f)) {
    fs.writeFileSync(dst + '.txt', fs.readFileSync(dst).toString('base64'));
    fs.rmSync(dst);
    dst += '.txt';
  }
  if (f === 'js/config.js') {
    const s = fs.readFileSync(dst, 'utf8');
    const t = s.replace('export const PACKED = false', 'export const PACKED = true');
    if (s === t) throw new Error('PACKED not found in config.js');
    fs.writeFileSync(dst, t);
  }
  const n = fs.statSync(dst).size;
  const name = path.relative(OUT, dst);
  total += n;
  big.push([n, name]);
  out.push({ as: name, path: dst });
}
console.log(
  `${files.length} files, ${(total / 1048576).toFixed(1)} MB (limits: 256 files, 64 MB in total, 32 MB per file)`,
);
console.log(
  big
    .sort((a, b) => b[0] - a[0])
    .slice(0, 6)
    .map(([n, f]) => `  ${(n / 1048576).toFixed(2)} MB  ${f}`)
    .join('\n'),
);
if (files.length > 256 || total > 64 * 1048576 || big[0][0] > 32 * 1048576) {
  console.error('Over the hosting limits');
  process.exit(1);
}
fs.writeFileSync(path.join(OUT, '..', path.basename(OUT) + '.files.json'), JSON.stringify(out, null, 1));
