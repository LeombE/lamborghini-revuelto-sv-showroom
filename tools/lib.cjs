// Shared by the tests: local static server + headless browser. See shot.cjs and play.cjs for usage. Run on its own
// (npm start) it only serves the showroom, which needs no packages.
const http = require('http');
const fs = require('fs');
const path = require('path');
const TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript',
  '.mjs': 'text/javascript',
  '.css': 'text/css',
  '.json': 'application/json',
  '.glb': 'model/gltf-binary',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.webp': 'image/webp',
  '.bin': 'application/octet-stream',
  '.woff2': 'font/woff2',
};
function serve(root, port = 0) {
  root = path.resolve(root);
  const s = http.createServer((q, a) => {
    const f = path.join(root, decodeURIComponent(q.url.split('?')[0]).replace(/\/$/, '/index.html'));
    if (!f.startsWith(root) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) {
      a.writeHead(404);
      return a.end();
    }
    a.writeHead(200, {
      'content-type': TYPES[path.extname(f)] ?? 'application/octet-stream',
      'content-length': fs.statSync(f).size,
      'cache-control': 'no-store',
    });
    fs.createReadStream(f).pipe(a);
  });
  return new Promise((done, fail) => {
    s.on('error', fail);
    s.listen(port, '127.0.0.1', () => done({ url: `http://127.0.0.1:${s.address().port}/`, close: () => s.close() }));
  });
}
// Open the page and wait until it is ready. errors collects every reported error
async function open({
  root = path.join(__dirname, '..'),
  size = [960, 540],
  q = 'test',
  manual = true,
  extra = '',
  timeout = 90000,
} = {}) {
  const { chromium } = require('playwright');
  const srv = await serve(root);
  const browser = await chromium.launch({
    args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
  });
  const page = await browser.newPage({ viewport: { width: size[0], height: size[1] } });
  const errors = [];
  page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
  page.on('console', (m) => {
    if (m.type() === 'error') errors.push('console: ' + m.text());
  });
  const close = async () => {
    await browser.close();
    srv.close();
  };
  try {
    await page.goto(`${srv.url}?q=${q}${manual ? '&manual=1' : ''}${extra ? '&' + extra : ''}`);
    await page.waitForFunction("window.__app && window.__app.status !== 'loading'", null, { timeout });
    const st = await page.evaluate('({status: __app.status, error: __app.error})');
    if (st.status !== 'ready') throw new Error('The page did not start: ' + st.error + '\n' + errors.join('\n'));
  } catch (e) {
    await close();
    throw new Error(e.message + (errors.length ? '\n' + errors.join('\n') : ''), { cause: e });
  }
  return { page, browser, errors, close, url: srv.url };
}
const args = (argv = process.argv.slice(2)) => {
  const o = { _: [] };
  for (let i = 0; i < argv.length; i++) {
    if (argv[i].startsWith('--')) {
      const k = argv[i].slice(2);
      o[k] = argv[i + 1] && !argv[i + 1].startsWith('--') ? argv[++i] : true;
    } else o._.push(argv[i]);
  }
  return o;
};
module.exports = { serve, open, args };
if (require.main === module)
  // Port 8080 if it is free, otherwise any free port
  serve(path.join(__dirname, '..'), 8080)
    .catch(() => serve(path.join(__dirname, '..')))
    .then((s) => console.log('Showroom running at ' + s.url + '  (Ctrl+C stops it)'));
