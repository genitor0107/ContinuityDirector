"""Command line for offline continuity review."""

import argparse
from contextlib import closing
from fractions import Fraction
import json
import http.client
from pathlib import Path
import sqlite3

from av.error import FFmpegError

from .inspection import inspect
from .project import Projects
from .report import report
from .review import candidates, decide, STATES
from .storage import Assets, Store, write_json


def main():
    parser = argparse.ArgumentParser(description="ContinuityDirector — offline video continuity review")
    parser.add_argument("--project-dir", type=Path, required=True)
    commands = parser.add_subparsers(dest="action", required=True)

    def command(name, help_text, *fields):
        cmd = commands.add_parser(name, help=help_text)
        for field in fields:
            cmd.add_argument(field)
        return cmd

    command("create", "Create a project and its first scene", "project", "title", "scene", "name")
    command("scene", "Add a scene", "project", "scene", "name")
    asset = command("asset", "Copy a source asset into the project")
    asset.add_argument("kind", choices=sorted(Assets.kinds))
    asset.add_argument("file", type=Path)
    index = command("inspect", "Index a clip or a candidate", "scene", "segment", "video_asset")
    index.add_argument("--parent", help="Parent segment in the same scene")
    index.add_argument("--start", type=Fraction, help="Beginning of the usable clip in source seconds")
    index.add_argument("--settings", type=Path, help="UTF-8 JSON object describing the external render")

    compare = command("compare", "List candidates and their boundary frames", "scene")
    compare.add_argument("--parent", help="Show only the direct alternatives for this parent")

    for status, verb in zip(STATES, ("approve", "reject", "unreview")):
        review = command(verb, f"Set segment review to {status}", "segment", "reviewer")
        review.add_argument("--note", default="")

    command("approve-frame", "Record a separate approval for an individual frame", "keyframe", "reviewer")
    approved = command("approved", "List approved segments")
    approved.add_argument("--scene")
    approved.add_argument("--output", type=Path, help="Write the JSON list to a new file")

    command("export", "Write production history to a new JSON file", "file")
    command("report", "Write a static HTML review bundle to a new directory", "directory")

    parser.add_argument("--comfy-url", default="http://127.0.0.1:8188")
    parser.add_argument("--comfy-timeout", type=float, default=30)
    command("comfy-check", "Check the selected local ComfyUI connection")
    command("comfy-preview", "Show workflow nodes and hash without submitting", "workflow")
    send = command("comfy-submit", "Submit an inspected workflow once", "scene", "label", "workflow")
    send.add_argument("--expect-hash", required=True)
    send.add_argument("--parent")
    send.add_argument("--end-from", action="store_true", help="Use the approved parent's ending frame")
    send.add_argument("--load-node", help="Standard LoadImage node ID for the ending frame")
    command("comfy-status", "Reconcile a saved ComfyUI job", "label")
    command("comfy-collect", "Recover supported output assets", "label")
    command("comfy-candidate", "Register a collected video as a candidate", "label", "asset", "segment")
    args = parser.parse_args()
    try:
        if args.action in {"comfy-check", "comfy-preview"}:
            print(json.dumps(comfy_action(None, args), ensure_ascii=True, indent=2))
            return
        root = args.project_dir
        if args.action != "create" and not (root / "project.sqlite").is_file():
            raise ValueError("Project not found. Run create first.")
        with closing(Store(root)) as store:
            result = execute(store, args)
    except (ValueError, KeyError, OSError, sqlite3.Error, FFmpegError, http.client.HTTPException) as error:
        parser.exit(1, f"director: {error}\n")
    if result is not None:
        print(json.dumps(result, ensure_ascii=True, indent=2))


def execute(store, args):
    if args.action.startswith("comfy-"):
        return comfy_action(store, args)
    projects = Projects(store)
    action = args.action
    if action == "create":
        return projects.create(args.project, args.title, args.scene, args.name)
    if action == "scene":
        return projects.scene(args.project, args.scene, args.name)
    if action == "asset":
        return Assets(store).add(args.file, args.kind)
    if action == "inspect":
        settings = json.loads(args.settings.read_bytes()) if args.settings is not None else None
        if args.settings is not None and not isinstance(settings, dict):
            raise ValueError("Generation settings must be a JSON object")
        return inspect(store, args.scene, args.segment, args.video_asset,
                       parent=args.parent, start_pts=args.start, settings=settings)
    if action == "compare":
        return candidates(store, args.scene, args.parent)
    if action in {"approve", "reject", "unreview"}:
        status = {"approve": "approved", "reject": "rejected", "unreview": "pending"}[action]
        return decide(store, args.segment, status, args.reviewer, args.note)
    if action == "approve-frame":
        return projects.approve(args.keyframe, args.reviewer)
    if action == "approved":
        result = candidates(store, args.scene, status="approved")
        if args.output is not None:
            write_json(args.output, result, replace=False)
            return
        return result
    if action == "export":
        return store.export(args.file)
    if action == "report":
        return str(report(store, args.directory))


def comfy_action(store, args):
    from . import comfy

    if args.action == "comfy-candidate":
        return comfy.register_candidate(store, args.label, args.asset, args.segment)
    client = comfy.Client(args.comfy_url, args.comfy_timeout)
    if args.action == "comfy-preview":
        graph, digest, settings = comfy.workflow(args.workflow)
        return {"server": client.url, "workflow_sha256": digest, "nodes": [
            node["class_type"] for node in graph.values()
        ], "numeric_settings": settings}
    if args.action == "comfy-check":
        client.json("/system_stats")
        return {"server": client.url, "reachable": True}
    if args.action == "comfy-submit":
        return comfy.submit(store, client, args)
    job = comfy.get_job(store, client, args.label)
    if args.action == "comfy-status":
        state, _ = comfy.reconcile(store, client, job)
        return {"state": state, "label": args.label}
    return comfy.recover(store, client, job)


if __name__ == "__main__":
    main()
