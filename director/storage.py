import hashlib
import json
import os
import shutil
import sqlite3
import uuid
from pathlib import Path


def packed(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path, data, *, replace=True):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(uuid.uuid4().hex + ".tmp")
    try:
        temp.write_text(
            json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8"
        )
        if replace:
            os.replace(temp, path)
        elif os.name == "nt":
            os.rename(temp, path)
        else:
            os.link(temp, path)
    finally:
        temp.unlink(missing_ok=True)


class Store:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.root / "project.sqlite", timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.execute("pragma foreign_keys=on")
        self.db.execute("pragma journal_mode=WAL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,title TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS scenes(id TEXT PRIMARY KEY,project TEXT REFERENCES projects NOT NULL,name TEXT NOT NULL,lock_json TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS assets(id TEXT PRIMARY KEY,kind TEXT NOT NULL,path TEXT NOT NULL,sha256 TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS segments(id TEXT PRIMARY KEY,scene TEXT REFERENCES scenes NOT NULL,video TEXT REFERENCES assets NOT NULL,
          parent TEXT REFERENCES segments,start_pts TEXT NOT NULL,end_pts TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS keyframes(id TEXT PRIMARY KEY,segment TEXT REFERENCES segments NOT NULL,asset TEXT REFERENCES assets NOT NULL,
          pts INTEGER NOT NULL,time_base TEXT NOT NULL,frame_index INTEGER NOT NULL,approved_by TEXT,UNIQUE(segment,frame_index));
        CREATE TABLE IF NOT EXISTS generation(segment TEXT PRIMARY KEY REFERENCES segments,settings TEXT NOT NULL,
          indexed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY,segment TEXT NOT NULL REFERENCES segments,
          status TEXT NOT NULL CHECK(status IN ('approved','rejected','pending')),
          reviewer TEXT NOT NULL,note TEXT NOT NULL,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS comfy_jobs(label TEXT PRIMARY KEY,prompt_id TEXT NOT NULL,
          server TEXT NOT NULL,scene TEXT NOT NULL REFERENCES scenes,parent TEXT REFERENCES segments,
          workflow_sha TEXT NOT NULL,settings TEXT NOT NULL,input_asset TEXT REFERENCES assets,state TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS comfy_outputs(job TEXT REFERENCES comfy_jobs,output_key TEXT NOT NULL,
          asset TEXT NOT NULL REFERENCES assets,PRIMARY KEY(job,output_key));
        CREATE INDEX IF NOT EXISTS reviews_segment_id ON reviews(segment,id);
        """)

    def close(self):
        self.db.close()

    def one(self, sql, args=()):
        row = self.db.execute(sql, args).fetchone()
        if row is None:
            raise KeyError(args)
        return dict(row)

    def rows(self, sql, args=()):
        return [dict(row) for row in self.db.execute(sql, args)]

    def export(self, path):
        with self.db:
            self.db.execute("BEGIN")
            tables = ("projects", "scenes", "assets", "segments", "keyframes", "generation", "reviews")
            snapshot = {"schema_version": 1}
            for table in tables:
                rows = self.rows("SELECT * FROM " + table + " ORDER BY rowid")
                snapshot[table] = rows
            for row in snapshot["generation"]:
                row["settings"] = json.loads(row["settings"])
            for row in snapshot["scenes"]:
                row["lock_json"] = json.loads(row["lock_json"])
            snapshot["comfy_jobs"] = self.rows(
                "SELECT label,prompt_id,scene,parent,workflow_sha,settings,input_asset,state FROM comfy_jobs ORDER BY rowid"
            )
            for row in snapshot["comfy_jobs"]:
                row["settings"] = json.loads(row["settings"])
            snapshot["comfy_outputs"] = self.rows("SELECT job,asset FROM comfy_outputs ORDER BY rowid")
            write_json(path, snapshot, replace=False)


class Assets:
    kinds = {"image", "video", "audio", "mask", "reference"}

    def __init__(self, store):
        self.s = store

    def add(self, source, kind):
        if kind not in self.kinds:
            raise ValueError(kind)
        source = Path(source)
        digest = sha(source)
        asset = kind + "-" + digest
        directory = self.s.root / "assets" / digest[:2]
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / (digest + source.suffix.lower())
        if not path.exists():
            temp = directory / uuid.uuid4().hex
            try:
                shutil.copyfile(source, temp)
                if sha(temp) != digest:
                    raise ValueError("Source changed during import")
                os.replace(temp, path)
            finally:
                temp.unlink(missing_ok=True)
        if sha(path) != digest:
            raise ValueError("Asset digest mismatch")
        with self.s.db:
            self.s.db.execute(
                "INSERT OR IGNORE INTO assets VALUES (?,?,?,?)",
                (asset, kind, str(path.relative_to(self.s.root)), digest),
            )
        return asset

    def path(self, asset):
        row = self.s.one("SELECT * FROM assets WHERE id=?", (asset,))
        path = (self.s.root / row["path"]).resolve()
        if not path.is_relative_to(self.s.root / "assets"):
            raise ValueError("Asset is outside the project asset directory")
        if sha(path) != row["sha256"]:
            raise ValueError("Asset integrity check failed")
        return path
