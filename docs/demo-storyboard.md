# Synthetic demo and capture plan

```text
parent (pending)
  ├─ take-a (same color and position at the cut → approved)
  └─ take-b (position and color jump at the cut → rejected)
```

The README screenshot shows both candidates. Compare **Parent end** with **Start** in each card. To show the status transition, run the installed CLI in PowerShell after the README demo, then open the two reports:

```powershell
$demo = ".\demo-output\project"
& $python -m director --project-dir $demo unreview take-a "Demo reviewer"
& $python -m director --project-dir $demo report .\demo-output\before-review
& $python -m director --project-dir $demo approve take-a "Demo reviewer" --note "Boundary reviewed"
& $python -m director --project-dir $demo report .\demo-output\after-review
Start-Process .\demo-output\before-review\index.html
Start-Process .\demo-output\after-review\index.html
```

## 45-second recording

| Time | View |
|---|---|
| 0–8 s | Start at the parent group and point to the two candidates. |
| 8–22 s | Scroll to the candidate cards. Point to the parent end and each candidate start. Play one clip briefly. |
| 22–34 s | Show the pending report, then the refreshed report where take-a is approved. |
| 34–45 s | Open the settings panel and show that the rejected candidate is retained for comparison. |

Capture the browser content area and use a local clean profile. Review the recording frame by frame for user names, absolute file paths, host names, credentials, private media and personal notifications before publishing. The supplied demo uses only synthetic geometry.
