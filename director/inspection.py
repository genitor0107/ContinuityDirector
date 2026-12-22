from fractions import Fraction
from uuid import uuid4
import av
from .storage import Assets, packed


def samples(source, interval=Fraction(1, 2), boundary=None):
    """Nearest presentation frame to each elapsed interval, plus both endpoints."""
    if interval <= 0:
        raise ValueError("Positive interval required")
    with av.open(str(source)) as container:
        if not container.streams.video:
            raise ValueError("Source contains no video stream")
        stream = container.streams.video[0]
        prev = None
        shown = -1
        for index, frame in enumerate(container.decode(stream)):
            if frame.pts is None or frame.time_base is None:
                raise ValueError("Missing presentation timestamp")
            t = frame.pts * frame.time_base
            current = (index, t, frame)
            if prev is None:
                target = t + interval
                yield current
                shown = index
            else:
                if t <= prev[1]:
                    raise ValueError("Non-monotonic presentation time")
                candidates = {}
                if boundary is not None and prev[1] < boundary <= t:
                    candidates[prev[0]] = prev
                    candidates[index] = current
                while target <= t:
                    pick = prev if target - prev[1] <= t - target else current
                    candidates[pick[0]] = pick
                    target += interval
                for k in sorted(candidates):
                    if k > shown:
                        yield candidates[k]
                        shown = k
            prev = current
        if prev is None:
            raise ValueError("Empty video")
        if prev[0] != shown:
            yield prev


def inspect(store, scene, segment, video, parent=None, start_pts=None, settings=None):
    if not segment.strip() or any(ord(c) < 32 for c in segment):
        raise ValueError("Invalid segment ID")
    store.one("SELECT id FROM scenes WHERE id=?", (scene,))
    asset = store.one("SELECT kind FROM assets WHERE id=?", (video,))
    if asset["kind"] != "video":
        raise ValueError("Inspect requires a video asset")
    if parent is not None:
        store.one("SELECT id FROM segments WHERE id=? AND scene=?", (parent, scene))
    if start_pts is not None and start_pts < 0:
        raise ValueError("Start must be nonnegative")
    recorded = packed(settings) if settings is not None else None
    existing = registered(store, scene, segment, video, parent, start_pts, recorded)
    if existing is not None:
        return existing

    assets = Assets(store)
    source = assets.path(video)
    image = store.root / (".frame-" + uuid4().hex + ".png")
    frames = []
    try:
        for index, timestamp, frame in samples(source, boundary=start_pts):
            frame.to_image().save(image)
            frames.append(dict(
                id=f"{segment}:{index}", segment=segment, asset=assets.add(image, "image"),
                pts=frame.pts, time_base=str(frame.time_base), frame_index=index,
                seconds=float(timestamp),
            ))
    finally:
        image.unlink(missing_ok=True)

    first, last = [
        row["pts"] * Fraction(row["time_base"]) for row in (frames[0], frames[-1])
    ]
    start = first if start_pts is None else start_pts
    if start > last:
        raise ValueError("Start is after the last video frame")

    with store.db:
        store.db.execute("BEGIN IMMEDIATE")
        existing = registered(store, scene, segment, video, parent, start_pts, recorded)
        if existing is not None:
            return existing
        store.db.execute(
            "INSERT INTO segments(id,scene,video,parent,start_pts,end_pts) VALUES (?,?,?,?,?,?)",
            (segment, scene, video, parent, str(start), str(last)),
        )
        store.db.executemany(
            """INSERT INTO keyframes(id,segment,asset,pts,time_base,frame_index)
            VALUES (:id,:segment,:asset,:pts,:time_base,:frame_index)""", frames,
        )
        store.db.execute(
            "INSERT INTO generation(segment,settings) VALUES (?,?)", (segment, recorded or "{}"),
        )
    return frames


def registered(store, scene, segment, video, parent, start, settings):
    rows = store.rows(
        """SELECT s.*,g.settings FROM segments s LEFT JOIN generation g ON g.segment=s.id
           WHERE s.id=?""", (segment,),
    )
    if not rows:
        return None
    row = rows[0]
    if (row["scene"], row["video"], row["parent"]) != (scene, video, parent):
        raise ValueError("Segment ID is already used by a different clip")
    if start is not None and Fraction(row["start_pts"]) != start:
        raise ValueError("Segment start differs from the original import")
    if settings is not None and (row["settings"] or "{}") != settings:
        raise ValueError("Generation settings differ from the original import")
    frames = store.rows("SELECT * FROM keyframes WHERE segment=? ORDER BY frame_index", (segment,))
    for frame in frames:
        frame.pop("approved_by")
        frame["seconds"] = float(frame["pts"] * Fraction(frame["time_base"]))
    return frames
