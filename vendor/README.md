# Bundled third-party files

The page runs without a build step or a package manager, so the libraries it needs are stored here. All of them are unmodified copies of the published npm packages; only the files that are actually loaded are kept.

| Folder | Package | Version | License | Used for |
|---|---|---|---|---|
| `three/` | [three](https://github.com/mrdoob/three.js) | 0.187.0 | MIT | rendering, GLB loading |
| `postprocessing/` | [postprocessing](https://github.com/pmndrs/postprocessing) | 6.39.6 | Zlib | SMAA anti-aliasing |
| `n8ao/` | [n8ao](https://github.com/N8python/n8ao) | 2.1.2 | CC0-1.0 | ambient occlusion |
| `three-mesh-bvh/` | [three-mesh-bvh](https://github.com/gkjohnson/three-mesh-bvh) | 0.10.1 | MIT | fast ray casts against the cabin for the seated camera |
| `meshopt/` | [meshoptimizer](https://github.com/zeux/meshoptimizer), reference decoder | 1.3.0 | MIT | reads compressed models where WebAssembly is blocked |
| `barlow/` | [Barlow](https://github.com/jpt/barlow) typeface, Latin subset, from [@fontsource/barlow](https://www.npmjs.com/package/@fontsource/barlow) | 6.0.1 | SIL OFL 1.1 | interface and in-car screens |

Each folder contains the license text of its package.
