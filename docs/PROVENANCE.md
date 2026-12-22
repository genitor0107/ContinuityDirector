# Source provenance and license review

This staging candidate was extracted from the local ContinuityDirector distribution under `director-core/`. That directory was outside the development Git repository. The original snapshots are identified by the SHA-256 values in [source-manifest.json](source-manifest.json). The supplied hashes identify input snapshots, not the adapted files.

| Files | Provenance |
| --- | --- |
| `director/storage.py` | Local Core SQLite store, content-addressed assets and JSON output. Narrowed to review tables and added guarded output and cleanup. |
| `director/project.py` | Local Core project, scene and frame approval implementation. Existing lock validation is available for callers supplying a lock. |
| `director/inspection.py` | Local Core PTS-based sampling. Added isolated frame staging, retry semantics and atomic candidate registration. |
| `director/__main__.py` | Local Core CLI entry point, adapted to offline review and reporting. |
| `director/__init__.py`, `requirements.txt` | Copied from local Core. |
| `director/review.py`, `director/report.py`, tests, demo and packaging | Authored for this staging candidate. The synthetic sample is generated from geometric shapes by the demo. |

The extraction contains no identified vendored DEAS, PromptForge, Qt, custom-node or ComfyUI code. These were outside the allowlist and were not copied. No model, credential, project database, production media or historical Git data is included.

The package declares PyAV (BSD-3-Clause upstream package metadata), NumPy (BSD-family and bundled component notices) and Pillow (MIT-CMU). PyAV uses FFmpeg, whose terms depend on the actual build and bundled libraries. The selected dependencies are installed as upstream packages. Wheels and their native libraries are not included in the handoff ZIP. Build dependencies are setuptools (MIT) and wheel (MIT). See the [PyAV license](https://github.com/PyAV-Org/PyAV/blob/master/LICENSE.txt), [FFmpeg legal information](https://ffmpeg.org/legal.html), [NumPy license](https://github.com/numpy/numpy/blob/main/LICENSE.txt) and [Pillow license](https://github.com/python-pillow/Pillow/blob/main/LICENSE).

The original Core had no root license. The owner confirmed individual development with Codex assistance and authorization to publish the synthetic example. The six imported inputs were traced to local creation and environment records. The review found no identifiable third-party source copied into these inputs. Apache-2.0 is approved for this Early Preview. See the root LICENSE and COPYRIGHT for the distribution terms and attribution. A binary redistribution would require a build-specific review of the native components and notices.

## Integration and release preparation

`director/comfy.py`, `tests/test_comfy.py`, the ComfyUI example graphs and the loopback PowerShell example were authored for Phase 2. The implementation uses public ComfyUI HTTP routes through the Python standard library and imports no ComfyUI source. Phase 2 also adapted the existing CLI and store. The docs screenshot depicts the offline demo made from synthetic geometric clips. No third-party media assets or model weights were included.
