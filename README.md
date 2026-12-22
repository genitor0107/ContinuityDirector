# ContinuityDirector

**AI Video Continuity & Review Toolkit for ComfyUI · v0.1.0 Early Preview**

Repeatedly generating and extending clips makes it easy to lose track of which take came from which parent, which settings produced it, and what you approved. ContinuityDirector gives ComfyUI users and local AI video editors a project record for those relationships. Compare the frames at a cut, record your decision, and optionally pass the approved final frame into the next ComfyUI workflow.

Start with the Windows offline demo below. It uses synthetic clips and works without ComfyUI, a GPU, an API key or model downloads.

[日本語](README.ja.md)

![Offline HTML review showing a parent clip and two synthetic candidates with different review states](docs/review.png)

## What you can do

- Organize clips and alternatives by parent segment, with boundary frames and explicit approval history.
- Compare candidates in a portable HTML report and export approved segments and history as JSON.
- Connect to your existing loopback ComfyUI, retrieve its outputs, and reuse an approved final frame.

## Quick Start · Offline synthetic demo

Use 64-bit Python 3.12 on Windows 11. Run the following from the source checkout in PowerShell.

```powershell
py -3.12 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install .
& $python examples\demo.py demo-output
Start-Process .\demo-output\review\index.html
```

The demo creates three short synthetic WebM clips. Compare **take-a** and **take-b** against the same parent. The report includes playable clips, start/end frames, the parent end frame, reviewer notes and an expandable settings panel. Copy the entire `review` directory to preserve the relative links. The report contains copies of source media and entered settings, so review its contents before sharing.

The demo and review require no GPU, API key, ComfyUI installation or model downloads. Installation needs access to the pinned Python packages. Use a WebM or browser-compatible MP4 for inline playback. PyAV may be able to extract frames from formats your browser cannot play. The source clip is linked in each card. Allow disk space for a managed copy of each clip, extracted frames and a second copy of the media per HTML bundle.

## Review your own clips

Run these in the same PowerShell session. Replace the example input paths with trusted local video files.

```powershell
$project = ".\my-review"
& $python -m director --project-dir $project create film "My film" courtyard "Courtyard"
$parent = & $python -m director --project-dir $project asset video .\parent.mp4 | ConvertFrom-Json
$take = & $python -m director --project-dir $project asset video .\take.mp4 | ConvertFrom-Json
& $python -m director --project-dir $project inspect courtyard parent $parent
& $python -m director --project-dir $project inspect courtyard take-a $take --parent parent
& $python -m director --project-dir $project compare courtyard --parent parent
& $python -m director --project-dir $project approve take-a "Reviewer" --note "Boundary accepted"
& $python -m director --project-dir $project approved --output .\approved.json
& $python -m director --project-dir $project export .\history.json
& $python -m director --project-dir $project report .\review
Start-Process .\review\index.html
```

Use `inspect --settings settings.json` to attach a UTF-8 JSON object with the model, workflow version, seed or other settings you recorded. The CLI stores the settings you supply. For overlap at the start of a candidate, `--start 3/20` sets the usable start to 0.15 seconds on the source presentation timeline. The first presented frame at or after that point is the start frame. The report also shows the immediately preceding frame when available. Video previews play the source clip in full.

Candidates start as pending. Use `reject` to record rejection and `unreview` to return a candidate to pending. The latest decision controls the status while the history export retains earlier decisions. Multiple candidates can be approved independently. `approve-frame` records a separate frame-level approval. Rerun an interrupted `inspect` with the same arguments. To register a changed candidate, choose a new ID. JSON exports and HTML bundles require fresh destination names.

This preview imports existing video and records external render settings. The ComfyUI integration below adds single-instance job submission and collection to the same review workflow.

## Development

```powershell
& $python -m unittest discover -s tests -v
```

See [contributing](CONTRIBUTING.md), [source provenance](docs/PROVENANCE.md), and [changelog](CHANGELOG.md).
## ComfyUI review (Phase 2)

**Existing users.** Start the ComfyUI you already use on loopback. Export a trusted workflow using **Save (API Format)**. The integration creates normal queue entries, files in ComfyUI's output directory, and a uniquely named input PNG if you reuse an approved end frame.

**New users.** Install [ComfyUI Portable](https://docs.comfy.org/installation/comfyui_portable_windows) separately. Start it locally and try the included standard-node workflow. The example produces an artificial video and image without checkpoints or custom nodes. It requires a ComfyUI build with EmptyImage, SaveWEBM and SaveImage.

In a PowerShell session with the Phase 1 venv installed:

```powershell
. .\examples\comfy-loopback.ps1
& $python -m director @comfy comfy-check
& $python -m director @comfy create film "My film" scene "Opening"
$parent = & $python -m director @comfy asset video .\examples\clips\parent.webm | ConvertFrom-Json
& $python -m director @comfy inspect scene parent $parent
$graph = ".\examples\comfy-standard.json"
& $python -m director @comfy comfy-preview $graph
$hash = Read-Host "Review the local JSON and paste its displayed workflow_sha256"
& $python -m director @comfy comfy-submit scene first $graph --expect-hash $hash --parent parent
& $python -m director @comfy comfy-status first
# When state is complete:
$outputs = & $python -m director @comfy comfy-collect first | ConvertFrom-Json
$video = ($outputs | Where-Object kind -eq video).id
& $python -m director @comfy comfy-candidate first $video take-a
& $python -m director @comfy approve take-a "Reviewer"
& $python -m director @comfy report .\comfy-review
```

To use the end frame, preview `examples/comfy-next.json`, then submit it under a fresh label with its own reviewed hash and `--parent take-a --end-from --load-node 1`. The upload replaces the selected standard LoadImage node's image input in the sent graph.

After a timeout, run `comfy-status` with the same label and URL, then repeat `comfy-collect` when complete. An ambiguous submit is reserved locally and never retried automatically. If the server assigned a different ID and the queue item has already disappeared, or if the server lost its history, check ComfyUI before using a fresh label. Imported PNG/JPEG/WebP are still images. Supported video containers are WebM, MP4 and MKV. Audio-only files, animations and previews stored as temporary outputs are excluded.

Local history stores the source graph hash, allowlisted numeric settings, prompt ID, uploaded input asset and collected asset IDs. Existing server-side input references and workflow text stay in ComfyUI. Image metadata and container/stream tags are stripped during recovery. Review visible pixels, audio, user-entered labels and notes before sharing. Use only trusted workflows because execution happens inside your ComfyUI.

## Verified environment and known issues

Windows x64 build 26300.10251, Python 3.12.10 and 3.12.11, and ComfyUI v0.46.0 at commit `a277b5b`. The integration was tested with standard CPU video and image nodes. Real GPU AI video generation, independent testing on a third party’s PC, other platforms and other server versions are unverified. No specific model is guaranteed. The ComfyUI server used an isolated source copy with existing dependency packages reused read-only. The Director package was also installed from source in a fresh venv.

See [recovery and troubleshooting](docs/recovery.md) for a lost submission response, a missing job after restart, or a preview codec issue. Manually entered settings, labels and notes are included in their associated output, so remove private text before sharing. Workflow hashes describe the saved source graph before any approved-frame binding.

## License

ContinuityDirector is licensed under the [Apache License, Version 2.0](LICENSE). See [copyright attribution](COPYRIGHT) and [third-party notices](THIRD_PARTY_NOTICES.md).
