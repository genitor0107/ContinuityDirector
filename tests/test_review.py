import json
from contextlib import closing
from fractions import Fraction
from pathlib import Path
import sqlite3
import unittest
from uuid import uuid4
import os
import shutil
from tempfile import gettempdir

import av
from PIL import Image

from director.inspection import inspect, samples
from director.project import Projects
from director.report import report
from director.review import candidates, decide
from director.storage import Assets, Store


def video(path):
    with av.open(str(path), "w") as output:
        stream = output.add_stream("ffv1", rate=10)
        stream.width = stream.height = 32
        stream.pix_fmt = "yuv420p"
        for color in ("red", "blue", "green", "red"):
            frame = av.VideoFrame.from_image(Image.new("RGB", (32, 32), color))
            for packet in stream.encode(frame):
                output.mux(packet)
        for packet in stream.encode():
            output.mux(packet)


class ReviewTest(unittest.TestCase):
    def setUp(self):
        base = Path(os.environ.get("CD_TEST_ROOT") or gettempdir())
        self.root = base / ("director-test-" + uuid4().hex)
        self.root.mkdir()
        self.addCleanup(shutil.rmtree, self.root)
        self.store = Store(self.root / "project")
        self.addCleanup(self.store.db.close)
        self.assets = Assets(self.store)
        self.projects = Projects(self.store)
        self.projects.create("p", '<Project "name">', "scene", "Scene")
        self.media = self.root / "test.mkv"
        video(self.media)
        self.asset = self.assets.add(self.media, "video")

    def index(self, name="parent", **options):
        return inspect(self.store, "scene", name, self.asset, **options)

    def test_content_addressed_source_and_integrity(self):
        copy = self.root / "duplicate.avi"
        shutil.copyfile(self.media, copy)
        self.assertEqual(self.assets.add(copy, "video"), self.asset)
        location = self.assets.path(self.asset)
        location.write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError, "integrity"):
            self.assets.path(self.asset)

    def test_boundary_selects_actual_pts_on_both_sides(self):
        self.index()
        self.index("child", parent="parent", start_pts=Fraction(3, 20))
        row, = candidates(self.store, "scene", "parent")
        self.assertEqual(row["before_start_frame"]["frame_index"], 1)
        self.assertEqual(row["start_frame"]["frame_index"], 2)
        self.assertEqual(row["end_frame"]["frame_index"], 3)
        self.assertEqual(row["parent"], "parent")

    def test_variable_frame_timing_is_sampled_by_pts(self):
        from av import VideoFrame

        source = self.root / "timing.mkv"
        with av.open(str(source), "w") as output:
            stream = output.add_stream("ffv1", rate=30)
            stream.width = stream.height = 32
            stream.pix_fmt = "yuv420p"
            for pts in (0, 3, 21, 23, 36):
                frame = VideoFrame.from_image(Image.new("RGB", (32, 32), "red"))
                frame.pts = pts
                frame.time_base = Fraction(1, 30)
                for packet in stream.encode(frame):
                    output.mux(packet)
            for packet in stream.encode():
                output.mux(packet)
        result = list(samples(source, boundary=Fraction(3, 4)))
        self.assertEqual([index for index, _, _ in result], [0, 2, 3, 4])
        self.assertGreater(result[2][1], Fraction(3, 4))

    def test_parent_must_belong_to_scene(self):
        self.index()
        self.projects.scene("p", "other", "Other")
        with self.assertRaises(KeyError):
            inspect(self.store, "other", "child", self.asset, parent="parent")
        self.assertEqual(candidates(self.store, "other"), [])

    def test_failed_import_recovers_without_partial_candidate(self):
        with self.assertRaisesRegex(ValueError, "after the last"):
            self.index(start_pts=Fraction(5))
        self.assertEqual(candidates(self.store), [])
        self.assertFalse(list(self.store.root.glob(".frame-*.png")))
        frames = self.index(start_pts=Fraction(1, 10), settings={"seed": 1})
        self.assertEqual(self.index(settings={"seed": 1}), frames)
        with self.assertRaisesRegex(ValueError, "settings differ"):
            self.index(settings={"seed": 2})

    def test_corrupt_video_does_not_prevent_retry(self):
        damaged = self.root / "invalid.mp4"
        damaged.write_text("not a video", encoding="utf-8")
        asset = self.assets.add(damaged, "video")
        with self.assertRaises(av.error.FFmpegError):
            inspect(self.store, "scene", "parent", asset)
        self.assertFalse(candidates(self.store))
        self.index()
        self.assertEqual(len(candidates(self.store)), 1)

    def test_review_events_survive_reopen_and_ignore_frame_approval(self):
        frames = self.index()
        self.projects.approve(frames[0]["id"], "reviewer")
        self.assertEqual(candidates(self.store)[0]["status"], "pending")
        for state in ("approved", "rejected", "pending", "approved"):
            decide(self.store, "parent", state, "reviewer")
        with closing(Store(self.store.root)) as reopened:
            row, = candidates(reopened, status="approved")
            self.assertEqual(row["reviewer"], "reviewer")
            path = self.root / "history.json"
            reopened.export(path)
        data = json.loads(path.read_bytes())
        self.assertEqual([event["status"] for event in data["reviews"]],
                         ["approved", "rejected", "pending", "approved"])
        with self.assertRaises(FileExistsError):
            self.store.export(path)

    def test_review_rejects_missing_candidate(self):
        with self.assertRaises(sqlite3.IntegrityError):
            decide(self.store, "missing", "approved", "reviewer")
        self.assertEqual(self.store.rows("SELECT * FROM reviews"), [])

    def test_report_is_portable_and_escapes_user_content(self):
        self.index(settings={"prompt": '<script>alert("test")</script>'})
        self.index("child", parent="parent")
        target = self.root / "review output"
        page = report(self.store, target)
        content = page.read_text(encoding="utf-8")
        self.assertIn("&lt;script&gt;", content)
        self.assertNotIn("<script>", content)
        self.assertIn("Parent end", content)
        self.assertIn("Alternatives after parent", content)
        self.assertIn("media/video-", content)
        self.assertNotIn(str(self.root), content)
        self.assertTrue(list((target / "media").glob("*.mkv")))
        with self.assertRaises(FileExistsError):
            report(self.store, target)

    def test_report_with_damaged_media_can_be_retried(self):
        self.index()
        path = self.assets.path(self.asset)
        original = path.read_bytes()
        path.write_bytes(b"damaged")
        target = self.root / "recoverable"
        with self.assertRaisesRegex(ValueError, "integrity"):
            report(self.store, target)
        self.assertFalse(target.exists())
        self.assertFalse(list(self.root.glob(".review-*")))
        path.write_bytes(original)
        self.assertTrue(report(self.store, target).is_file())
