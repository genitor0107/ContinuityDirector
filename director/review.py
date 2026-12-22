"""Review decisions and shared candidate data for CLI and HTML."""

from fractions import Fraction
import json

STATES = ("approved", "rejected", "pending")


def decide(store, segment, status, reviewer, note=""):
    if status not in STATES or not reviewer.strip():
        raise ValueError("A valid status and a named reviewer are required")
    with store.db:
        event = store.db.execute(
            "INSERT INTO reviews(segment,status,reviewer,note) VALUES (?,?,?,?) RETURNING *",
            (segment, status, reviewer.strip(), note),
        ).fetchone()
    return dict(event)


def candidates(store, scene=None, parent=None, status=None):
    if scene is not None:
        store.one("SELECT id FROM scenes WHERE id=?", (scene,))
    if parent is not None:
        store.one("SELECT id FROM segments WHERE id=? AND scene=?", (parent, scene))
    with store.db:
        store.db.execute("BEGIN")
        rows = store.rows(
            """SELECT s.*, a.path AS video_path, a.sha256 AS video_sha256,
                      m.settings, m.indexed_at, COALESCE(r.status,'pending') AS status,
                      r.reviewer, r.note, r.created_at AS reviewed_at
               FROM segments s JOIN assets a ON a.id=s.video
               LEFT JOIN generation m ON m.segment=s.id
               LEFT JOIN reviews r ON r.id=(
                   SELECT MAX(id) FROM reviews WHERE segment=s.id
               )
               WHERE (? IS NULL OR s.scene=?)
                 AND (? IS NULL OR s.parent=?)
                 AND (? IS NULL OR COALESCE(r.status,'pending')=?)
               ORDER BY s.scene,s.rowid""", (scene, scene, parent, parent, status, status),
        )
        for row in rows:
            frames = store.rows(
                """SELECT k.*, a.path FROM keyframes k JOIN assets a ON a.id=k.asset
                   WHERE k.segment=? ORDER BY k.frame_index""", (row["id"],),
            )
            if not frames:
                raise ValueError(f"Segment {row['id']} has no indexed frames")
            start = Fraction(row["start_pts"])
            first = next(
                i for i, frame in enumerate(frames)
                if frame["pts"] * Fraction(frame["time_base"]) >= start
            )
            row["settings"] = json.loads(row["settings"] or "{}")
            row["start_frame"] = frames[first]
            row["end_frame"] = frames[-1]
            row["before_start_frame"] = frames[first - 1] if first else None
    return rows
