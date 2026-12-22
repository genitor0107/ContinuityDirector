from .storage import packed


class Projects:
    def __init__(self, store):
        self.s = store

    def create(self, project, title, scene, name, lock=None):
        with self.s.db:
            self.s.db.execute("INSERT INTO projects VALUES (?,?)", (project, title))
            self.scene(project, scene, name, lock)

    def scene(self, project, scene, name, lock=None):
        if lock is None:
            lock = {}
        if lock:
            self.validate_lock(lock)
        with self.s.db:
            self.s.db.execute(
                "INSERT INTO scenes VALUES (?,?,?,?)",
                (scene, project, name, packed(lock)),
            )

    def validate_lock(self, lock):
        for key in (
            "original",
            "style",
            "cast",
            "character_count",
            "allow_new",
            "background",
            "buildings",
            "camera",
        ):
            if key not in lock:
                raise ValueError("Scene Lock missing " + key)
        for asset in [lock["original"], *lock["background"]]:
            self.s.one("SELECT id FROM assets WHERE id=?", (asset,))
        for char in lock["cast"]:
            if not all(k in char for k in ("id", "appearance", "costume")):
                raise ValueError("Incomplete character")

    def approve(self, keyframe, reviewer):
        if not reviewer.strip():
            raise ValueError("Named human reviewer required")
        with self.s.db:
            self.s.one("SELECT id FROM keyframes WHERE id=?", (keyframe,))
            self.s.db.execute(
                "UPDATE keyframes SET approved_by=? WHERE id=?", (reviewer, keyframe)
            )
