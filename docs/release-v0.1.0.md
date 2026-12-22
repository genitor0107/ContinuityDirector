# ContinuityDirector v0.1.0 — Early Preview

ContinuityDirector is an AI Video Continuity & Review Toolkit for ComfyUI. Keep track of which outputs came from which job, compare the frames at a cut, and record the editor's decision. Start offline with the synthetic demo, then connect to a loopback ComfyUI and carry an approved clip's final frame into the next workflow.

- Offline project, asset, boundary-frame and candidate management
- Portable HTML review plus explicit CLI approval and rejection
- Single-instance ComfyUI job submission, status reconciliation and recoverable media collection
- Production history and approval list export

Validated on Windows x64, Python 3.12 and ComfyUI v0.46.0. The ComfyUI integration was exercised with checkpoint-free CPU video and image nodes. GPU model compatibility, other ComfyUI versions and other operating systems remain unverified.

## English launch copy

ContinuityDirector is a local review toolkit for AI video made with ComfyUI. Compare the last frame of a parent clip with the first frames of its alternatives, track what you approved, and reuse the approved final frame in the next workflow. The included offline demo uses synthetic clips, so you can try the review process before connecting ComfyUI.

## Install

Use 64-bit Python 3.12 on Windows. From an approved source checkout, create a venv, install with pip and run the offline demo as shown in the README. No ComfyUI or model is required for the demo. The optional ComfyUI integration uses a separately installed loopback instance. Independent third-party PC testing remains pending.
