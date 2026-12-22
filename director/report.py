"""Create a portable, script-free review bundle."""

from fractions import Fraction
from html import escape
import json
from pathlib import Path
import re
import shutil
from urllib.parse import quote
from uuid import uuid4

from .review import candidates
from .storage import Assets


CSS = """
:root{color-scheme:dark;font:16px system-ui;background:#11151d;color:#eef3fb}
body{max-width:1440px;margin:0 auto;padding:36px 28px 64px}
h1,h2,h3,h4,p,figure{margin:0}
header{border-bottom:1px solid #303b4d;padding-bottom:22px}
h1{font-size:clamp(2rem,5vw,3rem);letter-spacing:-.045em}
h2{font-size:1.5rem;margin-bottom:14px}
h3{font-size:1rem;margin-bottom:12px;color:#cbd8ee}
h4{font-size:1.2rem;overflow-wrap:anywhere}
p,figcaption,summary{color:#b9c7dc}
p{margin-top:6px}
.scene{margin-top:28px}
.group{margin-top:16px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,470px),1fr));gap:16px}
.card{min-width:0;background:#1b2331;border:1px solid #344159;border-radius:12px;padding:16px}
.card-head{display:flex;gap:12px;align-items:flex-start;justify-content:space-between}
.status{border-radius:20px;padding:3px 9px;font-size:.85rem;font-weight:650;background:#3a4356}
.approved{background:#145947;color:#e2fff4}.rejected{background:#792f3b;color:#fff0f0}
video{display:block;width:100%;max-height:240px;background:#0d1119;border-radius:6px;margin-top:12px}
.frames{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,122px),1fr));gap:8px;margin-top:12px}
img{display:block;width:100%;height:auto;max-height:152px;object-fit:contain;background:#0e141d;border-radius:4px}
figcaption{font-size:.78rem;margin-top:4px;overflow-wrap:anywhere}
details{margin-top:12px}summary{cursor:pointer}
pre{font-size:.8rem;white-space:pre-wrap;overflow-wrap:anywhere}
a{color:#a9d4ff}
"""


def report(store, destination):
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError(f"Report directory already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = destination.with_name(".review-" + uuid4().hex)
    staging.mkdir()
    try:
        (staging / "media").mkdir()
        document = render(store, staging)
        (staging / "index.html").write_text(document, encoding="utf-8")
        staging.rename(destination)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return destination / "index.html"


def render(store, bundle):
    assets = Assets(store)
    exported = {}

    def media(asset):
        if asset not in exported:
            if not re.fullmatch(r"[a-z]+-[0-9a-f]{64}", asset):
                raise ValueError("Invalid media asset ID")
            source = assets.path(asset)
            # Asset IDs are content-addressed. The extension is only for browser type detection.
            name = asset + source.suffix.lower()
            shutil.copyfile(source, bundle / "media" / name)
            exported[asset] = "media/" + quote(name)
        return exported[asset]

    def figure(frame, label):
        src = media(frame["asset"])
        timestamp = frame["pts"] * float(Fraction(frame["time_base"]))
        return (
            f'<figure><img src="{src}" alt="{label}">'
            f'<figcaption>{label} · {timestamp:.3f} s</figcaption></figure>'
        )

    def card(row, parent_row):
        start, end = row["start_frame"], row["end_frame"]
        frames = []
        if parent_row:
            frames.append(figure(parent_row["end_frame"], "Parent end"))
        if row["before_start_frame"]:
            frames.append(figure(row["before_start_frame"], "Before candidate start"))
        frames.extend([figure(start, "Start"), figure(end, "End")])
        video = media(row["video"])
        metadata = escape(json.dumps(
            {"settings": row["settings"], "video_asset": row["video"],
             "sha256": row["video_sha256"], "relative_path": row["video_path"],
             "indexed_at_utc": row["indexed_at"], "reviewer": row["reviewer"], "reviewed_at_utc": row["reviewed_at"], "note": row["note"]},
            indent=2, ensure_ascii=False,
        ))
        status = row["status"]
        relation = ("Derived from " + escape(row["parent"])) if row["parent"] else "Root segment"
        return (
            '<article class="card"><div class="card-head">'
            f'<h4>{escape(row["id"])}</h4><span class="status {status}">{status.title()}</span></div>'
            f'<p>{relation}</p><video controls preload="none" poster="{media(start["asset"])}" src="{video}"></video>'
            f'<div class="frames">{"".join(frames)}</div>'
            f'<details><summary>Generation settings, source and review</summary>'
            f'<pre>{metadata}</pre><a href="{video}">Open source clip</a></details></article>'
        )

    rows = candidates(store)
    by_id = {row["id"]: row for row in rows}
    grouped = {}
    for row in rows:
        grouped.setdefault(row["scene"], {}).setdefault(row["parent"], []).append(row)
    scenes = []
    for scene in store.rows(
        "SELECT s.id,s.name,p.title FROM scenes s JOIN projects p ON p.id=s.project ORDER BY s.rowid"
    ):
        groups = []
        for parent, alternatives in grouped.get(scene["id"], {}).items():
            heading = "Alternatives after " + escape(parent) if parent else "Root segments"
            cards = "".join(card(row, by_id.get(parent)) for row in alternatives)
            groups.append(f'<section class="group"><h3>{heading}</h3><div class="grid">{cards}</div></section>')
        scenes.append(
            f'<section class="scene"><h2>{escape(scene["title"])} / {escape(scene["name"])}</h2>'
            + ("".join(groups) or "<p>No clips registered.</p>") + "</section>"
        )
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
        'style-src \'unsafe-inline\'; img-src \'self\' file:; media-src \'self\' file:; '
        'base-uri \'none\'; form-action \'none\'">'
        f'<title>Continuity review</title><style>{CSS}</style><body>'
        '<header><h1>Continuity review</h1></header>'
        f'<main>{"".join(scenes)}</main></body></html>'
    )
