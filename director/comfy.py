import hashlib
import http.client
import json
from pathlib import Path, PureWindowsPath
import re
import shutil
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler, Request
from uuid import uuid4

import av
from PIL import Image

from .inspection import inspect
from .review import candidates
from .storage import Assets, packed


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Client:
    def __init__(self, url, timeout):
        parsed = urlsplit(url)
        if (parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}
                or parsed.username is not None or parsed.password is not None
                or parsed.path not in {"", "/"} or parsed.query or parsed.fragment):
            raise ValueError("Use a loopback HTTP URL without credentials or a path")
        if not 0 < timeout <= 300:
            raise ValueError("Timeout must be between 0 and 300 seconds")
        self.url, self.timeout = url.rstrip("/"), timeout
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def request(self, route, data=None, content_type="application/json"):
        request = Request(self.url + route, data=data, headers={"Content-Type": content_type})
        try:
            return self.opener.open(request, timeout=self.timeout)
        except HTTPError as error:
            error.close()
            raise ValueError(f"ComfyUI returned HTTP {error.code}") from None
        except (URLError, OSError, http.client.HTTPException):
            raise ValueError("ComfyUI connection failed or timed out") from None

    def json(self, route, data=None):
        with self.request(route, None if data is None else packed(data).encode()) as reply:
            try:
                return json.load(reply)
            except (ValueError, OSError, http.client.HTTPException):
                raise ValueError("Incomplete or invalid response from ComfyUI") from None

    def upload(self, path):
        boundary = uuid4().hex
        name = "continuity-" + uuid4().hex + ".png"
        header = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\n'
            'Content-Type: image/png\r\n\r\n'
        ).encode()
        with self.request("/upload/image", header + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode(),
                          f"multipart/form-data; boundary={boundary}") as reply:
            result = json.load(reply)
        if result.get("name") != name or result.get("subfolder") or result.get("type") != "input":
            raise ValueError("Unexpected upload destination")
        return name


KINDS = {".png": "image", ".jpg": "image", ".jpeg": "image",
         ".webp": "image", ".webm": "video", ".mp4": "video", ".mkv": "video"}
SAFE_NUMBERS = {"seed", "steps", "cfg", "denoise", "width", "height", "fps", "batch_size"}


def workflow(path):
    graph = json.loads(Path(path).read_bytes())
    if not isinstance(graph, dict) or not graph or any(
        not re.fullmatch(r"[A-Za-z0-9:_-]+", k) or not isinstance(v, dict)
        or not isinstance(v.get("class_type"), str) or not isinstance(v.get("inputs"), dict)
        for k, v in graph.items()
    ):
        raise ValueError("Export the workflow in ComfyUI API format")
    digest = hashlib.sha256(packed(graph).encode()).hexdigest()
    settings = {key: {k: v for k, v in node["inputs"].items()
                      if k in SAFE_NUMBERS and type(v) in {int, float}}
                for key, node in graph.items() if key.isdecimal()}
    return graph, digest, {key: values for key, values in settings.items() if values}


def submit(store, client, args):
    graph, digest, settings = workflow(args.workflow)
    if args.expect_hash != digest:
        raise ValueError("Run comfy-preview and supply the matching --expect-hash")
    store.one("SELECT id FROM scenes WHERE id=?", (args.scene,))
    if args.parent:
        store.one("SELECT id FROM segments WHERE scene=? AND id=?", (args.scene, args.parent))
    frame = None
    if args.end_from:
        if not args.parent or not args.load_node:
            raise ValueError("Specify --parent and --load-node for the approved end frame")
        approved = {row["id"]: row for row in candidates(store, args.scene, status="approved")}
        if args.parent not in approved:
            raise ValueError("The parent must be approved before using its end frame")
        node = graph.get(args.load_node, {})
        if node.get("class_type") != "LoadImage" or not isinstance(node["inputs"].get("image"), str):
            raise ValueError("--load-node must identify a standard LoadImage node")
        frame = approved[args.parent]["end_frame"]["asset"]
    # Reserve the label and requested ID before any side effects. Never resend this label.
    ident = str(uuid4())
    with store.db:
        store.db.execute(
            """INSERT INTO comfy_jobs(label,prompt_id,server,scene,parent,workflow_sha,settings,input_asset,state)
               VALUES (?,?,?,?,?,?,?,?, 'uncertain')""",
            (args.label, ident, client.url, args.scene, args.parent, digest, packed(settings), frame),
        )
    if frame:
        graph[args.load_node]["inputs"]["image"] = client.upload(Assets(store).path(frame))
    result = client.json("/prompt", {"prompt": graph, "prompt_id": ident, "client_id": ident})
    returned = result.get("prompt_id")
    if not isinstance(returned, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", returned):
        raise ValueError("Prompt acknowledgement was invalid; reconcile with comfy-status")
    with store.db:
        store.db.execute("UPDATE comfy_jobs SET prompt_id=?,state='queued' WHERE label=?",
                         (returned, args.label))
    return {"prompt_id": returned, "state": "queued"}


def get_job(store, client, label):
    job = store.one("SELECT * FROM comfy_jobs WHERE label=?", (label,))
    if job["server"] != client.url:
        raise ValueError("The URL differs from the job's original ComfyUI connection")
    return job


def reconcile(store, client, job):
    ident = job["prompt_id"]
    history = client.json("/history/" + ident)
    entry = history.get(ident)
    if entry is not None:
        status = entry.get("status", {})
        state = "complete" if status.get("completed") and status.get("status_str") == "success" else "failed"
    else:
        queue = client.json("/queue")
        state = "not_found"
        for key, candidate in (("queue_pending", "queued"), ("queue_running", "running")):
            for row in queue.get(key, []):
                if isinstance(row, list) and len(row) >= 2 and row[1] == ident:
                    state = candidate
                # Older servers may assign their own ID. The submitted client marker is stable.
                if (isinstance(row, list) and len(row) >= 4 and isinstance(row[3], dict)
                        and row[3].get("client_id") == ident and re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", str(row[1]))):
                    ident, state = str(row[1]), candidate
    with store.db:
        store.db.execute("UPDATE comfy_jobs SET prompt_id=?,state=? WHERE label=?",
                         (ident, state, job["label"]))
    return state, entry


def component(value):
    if (not isinstance(value, str) or not value or value in {".", ".."}
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', value)
            or value.endswith((".", " ")) or PureWindowsPath(value).is_reserved()):
        raise ValueError("Unsafe output path returned by ComfyUI")
    return value


def recover(store, client, job):
    state, entry = reconcile(store, client, job)
    if state != "complete":
        raise ValueError(f"Outputs cannot be collected while job state is {state}")
    assets = Assets(store)
    for node in entry.get("outputs", {}).values():
        for group in ("images", "videos", "gifs"):
            for item in node.get(group, []):
                if item.get("type") != "output":
                    continue
                filename = component(item["filename"])
                subfolder = item.get("subfolder") or ""
                if subfolder:
                    subfolder = "/".join(component(part) for part in subfolder.split("/"))
                suffix = Path(filename).suffix.lower()
                if suffix not in KINDS:
                    continue
                key = hashlib.sha256(packed([subfolder, filename]).encode()).hexdigest()
                if store.rows("SELECT asset FROM comfy_outputs WHERE job=? AND output_key=?", (job["label"], key)):
                    continue
                route = "/view?" + urlencode({"filename": filename, "subfolder": subfolder, "type": "output"})
                raw = store.root / (".download-" + uuid4().hex + suffix)
                clean = store.root / (".clean-" + uuid4().hex + suffix)
                try:
                    with client.request(route) as response, raw.open("xb") as file:
                        length = response.headers.get("Content-Length")
                        shutil.copyfileobj(response, file)
                    if length is not None and raw.stat().st_size != int(length):
                        raise ValueError("Incomplete output download; retry comfy-collect")
                    clean_media(raw, clean, KINDS[suffix])
                    asset = assets.add(clean, KINDS[suffix])
                    with store.db:
                        store.db.execute("INSERT OR IGNORE INTO comfy_outputs VALUES (?,?,?)",
                                         (job["label"], key, asset))
                finally:
                    raw.unlink(missing_ok=True)
                    clean.unlink(missing_ok=True)
    return output_rows(store, job["label"])


def clean_media(raw, clean, kind):
    if kind == "image":
        with Image.open(raw) as image:
            if getattr(image, "n_frames", 1) != 1:
                raise ValueError("Animated image output is unsupported")
            image = image.convert("RGB" if clean.suffix in {".jpg", ".jpeg"} else "RGBA")
            image.info.clear()
            image.save(clean)
    else:
        with av.open(str(raw)) as source, av.open(str(clean), "w") as target:
            if not source.streams.video:
                raise ValueError("The output contains no video stream")
            streams = {}
            for stream in source.streams:
                if stream.type in {"video", "audio"}:
                    output = target.add_stream_from_template(stream)
                    output.metadata.clear()
                    streams[stream.index] = output
            for packet in source.demux():
                if packet.dts is not None and packet.stream.index in streams:
                    packet.stream = streams[packet.stream.index]
                    target.mux(packet)


def output_rows(store, label):
    return store.rows(
        """SELECT a.id,a.kind FROM comfy_outputs o JOIN assets a ON a.id=o.asset
           WHERE o.job=? GROUP BY a.id,a.kind ORDER BY a.id""", (label,),
    )


def register_candidate(store, label, video, segment):
    job = store.one("SELECT * FROM comfy_jobs WHERE label=?", (label,))
    if {"id": video, "kind": "video"} not in output_rows(store, label):
        raise ValueError("Use a collected video asset from this job")
    settings = {"prompt_id": job["prompt_id"], "workflow_sha256": job["workflow_sha"],
                "numeric_settings": json.loads(job["settings"]), "input_asset": job["input_asset"]}
    return inspect(store, job["scene"], segment, video, parent=job["parent"], settings=settings)
