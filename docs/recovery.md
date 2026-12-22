# Recover a ComfyUI job

1. Keep the original project and label. Run `comfy-status LABEL` with the original loopback URL. A dropped POST response may arrive after ComfyUI already accepted the job.
2. If the state is complete, run `comfy-collect LABEL` again. Previously registered outputs are retained. If a job is running or queued, wait and recheck.
3. If the server returns no matching job, check the queue, history and output directory in ComfyUI. Restarting may discard the server-side history. On older versions that replace the supplied ID, a completed job can also be difficult to identify after a lost acknowledgement.
4. If you can positively identify the old output on disk, use `asset video FILE` followed by `inspect SCENE SEGMENT ASSET --parent PARENT`. If known, record a provenance note with `--settings`. This makes a manual candidate. The old job record remains unresolved.
5. Only use a new label to submit again after checking the previous job stopped, failed or is otherwise accounted for. Do not clear the shared ComfyUI queue to recover a label.

A connection error usually indicates that ComfyUI is stopped, the configured port differs, or the response timed out. A browser preview problem can also be a local codec issue. If the clip opens in an external player, compare the extracted frames and use a browser-compatible WebM or MP4 for the inline preview.
