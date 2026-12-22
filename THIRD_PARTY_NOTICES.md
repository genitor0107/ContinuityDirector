# Third-party components

This inventory covers the proposed source-only distribution. The listed packages and server are installed separately. The source archive contains no dependency wheels, native libraries, ComfyUI source, custom nodes, model weights, or LoRAs.

| Component | Role | Upstream license or notice |
|---|---|---|
| Python 3.12 | Interpreter and standard library | [PSF terms and bundled notices](https://docs.python.org/3/license.html) |
| PyAV 19.0.2 | Video I/O | BSD-3-Clause in the reviewed Windows distribution metadata. [PyAV license](https://github.com/PyAV-Org/PyAV/blob/master/LICENSE.txt) |
| FFmpeg | Native media libraries used by PyAV | Terms depend on the actual build and enabled components. [FFmpeg licensing](https://ffmpeg.org/legal.html) |
| NumPy 2.5.5 | Media-array dependency | The reviewed Windows distribution declares BSD-3-Clause, 0BSD, MIT, Zlib and CC0-1.0 for its components. [NumPy license and notices](https://github.com/numpy/numpy/blob/main/LICENSE.txt) |
| Pillow 13.0.0 | Image decoding and encoding | MIT-CMU in the reviewed Windows distribution metadata. [Pillow license](https://github.com/python-pillow/Pillow/blob/main/LICENSE) |
| setuptools 80.9.0 and wheel 0.45.1 | Build dependencies | MIT in the installed setuptools metadata and wheel license file. [setuptools](https://pypi.org/project/setuptools/80.9.0/) · [wheel](https://pypi.org/project/wheel/0.45.1/) |
| ComfyUI | Optional server accessed over its public loopback HTTP API | GPL v3 upstream. [ComfyUI license](https://github.com/Comfy-Org/ComfyUI/blob/master/LICENSE) |

Attributions for separately installed dependencies remain with their distributions. Preserve any applicable license and notice for material actually incorporated into a release. No upstream NOTICE to reproduce was identified in the present allowlist. Review the actual native builds and notices separately if publishing a binary bundle.
