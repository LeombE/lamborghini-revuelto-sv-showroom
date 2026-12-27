// Reads binary files (car models, lightmaps) and returns a Uint8Array.
// Some hosts do not serve .glb and .bin files, and visitors would then see the blockout car. Packing therefore turns
// them into base64 text files of the same name plus .txt and sets PACKED in config.js to true. The unpacked project
// reads the original files directly.
import { PACKED } from '../config.js';

const fromText = (u8) => {
  const s = new TextDecoder().decode(u8);
  if (Uint8Array.fromBase64) return Uint8Array.fromBase64(s);
  const b = atob(s);
  const out = new Uint8Array(b.length);
  for (let i = 0; i < out.length; i++) out[i] = b.charCodeAt(i);
  return out;
};

const STALL = 20000; // No data at all for this long (ms) counts as a dropped connection
async function download(url, onBytes) {
  const stop = new AbortController();
  let timer = 0;
  const alive = () => {
    clearTimeout(timer);
    timer = setTimeout(() => stop.abort(new Error('the download stalled')), STALL);
  };
  alive();
  try {
    const res = await fetch(url, { signal: stop.signal });
    alive();
    if (!res.ok) throw Object.assign(new Error('HTTP ' + res.status), { final: res.status < 500 });
    const total = +res.headers.get('content-length') || 0;
    onBytes(0, total);
    let raw;
    if (!res.body?.getReader) raw = new Uint8Array(await res.arrayBuffer());
    else {
      const reader = res.body.getReader();
      const chunks = [];
      let n = 0;
      let at = 0;
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        alive();
        chunks.push(value);
        n += value.length;
        onBytes(n, total);
      }
      raw = new Uint8Array(n);
      for (const c of chunks) {
        raw.set(c, at);
        at += c.length;
      }
    }
    onBytes(raw.length, raw.length);
    return raw;
  } finally {
    clearTimeout(timer);
  }
}

// onBytes(downloaded, total or 0): download progress, measured on the file actually sent over the network. One retry
// after a dropped connection, a stall or a temporary server error; a missing file fails right away.
export async function readBinary(url, onBytes = () => {}) {
  const path = PACKED ? url + '.txt' : url;
  const raw = await download(path, onBytes).catch((e) => {
    if (e.final) throw e;
    return new Promise((r) => setTimeout(r, 500)).then(() => download(path, onBytes));
  });
  return PACKED ? fromText(raw) : raw;
}
