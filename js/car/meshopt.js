// Decoder for compressed GLBs: prefers the WebAssembly version (fast); where the page environment does not allow
// WebAssembly, it falls back to the pure JavaScript version (a bit slower, same result).
export async function meshoptDecoder() {
  try {
    const { MeshoptDecoder: d } = await import('three/addons/libs/meshopt_decoder.module.js');
    await d.ready;
    if (d.supported) return d;
  } catch {
    /* Use the fallback */
  }
  return (await import('../../vendor/meshopt/meshopt_decoder_reference.js')).MeshoptDecoder;
}
