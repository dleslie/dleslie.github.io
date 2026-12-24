// Generated from apps.toml by scripts/sync_apps.py — do not edit manually.
window.__WEB_APPS__ = [
  {
    "id": "sega-dev",
    "name": "Sega Genesis / CD / 32X Dev Suite",
    "description": "Development and architectural verification suite for Sega Genesis, Sega CD, and Sega 32X with standalone PicoDrive WebAssembly demos and 48-word hardware telemetry.",
    "entry": "./sega-dev/",
    "tags": [
      "WebAssembly",
      "Sega 32X",
      "Sega CD",
      "Genesis",
      "PicoDrive",
      "Single-File"
    ],
    "license": "MIT; bundled emulator cores are non-commercial",
    "licenses": [
      {
        "label": "LICENSE",
        "url": "https://github.com/dleslie/sega-32x-cd-genesis-dev-skill/blob/master/LICENSE"
      },
      {
        "label": "artifacts/LICENSES.md",
        "url": "https://github.com/dleslie/sega-32x-cd-genesis-dev-skill/blob/master/artifacts/LICENSES.md"
      }
    ],
    "links": [],
    "version": "v1.0.0",
    "github_url": "https://github.com/dleslie/sega-32x-cd-genesis-dev-skill"
  },
  {
    "id": "wasm-deploy",
    "name": "WASM Deploy & Shader Suite",
    "description": "Standalone single-file WebAssembly deployment suite and WebGL Libretro GLSL shader pipeline supporting CRT, handheld LCD, vintage monitor, vector glow, and scaling presets.",
    "entry": "./wasm-deploy/",
    "tags": [
      "WebAssembly",
      "Libretro",
      "GLSL Shaders",
      "WebGL",
      "Single-File",
      "localStorage"
    ],
    "license": "MIT; third-party shader notices apply",
    "licenses": [
      {
        "label": "LICENSE",
        "url": "https://github.com/dleslie/wasm-deploy-skill/blob/master/LICENSE"
      }
    ],
    "links": [
      {
        "label": "shader demo",
        "url": "./wasm-deploy/demo/"
      }
    ],
    "version": "v1.2.0",
    "github_url": "https://github.com/dleslie/wasm-deploy-skill"
  }
];
