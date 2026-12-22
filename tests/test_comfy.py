import io
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
from PIL import Image

import test_review
from director.comfy import Client, component, get_job, output_rows, recover, reconcile, submit, workflow


class ComfyTest(unittest.TestCase):
    # Reuse only the test fixture; the original regression suite runs separately.
    setUp = test_review.ReviewTest.setUp
    def test_lost_ack_and_retry_without_resubmit(self):
        graph = self.root / "workflow.json"
        graph.write_text(json.dumps({"1": {"class_type": "TestNode", "inputs": {
            "seed": 43, "token": "synthetic-value", "prompt": "synthetic private text"}}}))
        _, digest, _ = workflow(graph)
        args = SimpleNamespace(workflow=graph, expect_hash=digest, scene="scene",
                               parent=None, label="run", end_from=False)
        api = Mock(url="http://127.0.0.1:8188")
        api.json.side_effect = ValueError("disconnected")
        with self.assertRaisesRegex(ValueError, "disconnected"):
            submit(self.store, api, args)
        with self.assertRaises(sqlite3.IntegrityError):
            submit(self.store, api, args)
        self.assertEqual(api.json.call_count, 1)
        job = get_job(self.store, api, "run")
        self.assertEqual(json.loads(job["settings"]), {"1": {"seed": 43}})
        api.json.side_effect = [{}, {"queue_running": [[0, job["prompt_id"]]]}]
        self.assertEqual(reconcile(self.store, api, job)[0], "running")
        state = {"status": {"completed": True, "status_str": "success"}, "outputs": {
            "2": {"images": [{"filename": "result.png", "type": "output"}]}}}
        api.json.side_effect = None
        api.json.return_value = {job["prompt_id"]: state}
        api.request.side_effect = ValueError("download interrupted")
        with self.assertRaisesRegex(ValueError, "download interrupted"):
            recover(self.store, api, job)
        self.assertFalse(output_rows(self.store, "run"))
        buf = io.BytesIO()
        from PIL.PngImagePlugin import PngInfo
        metadata = PngInfo()
        metadata.add_text("prompt", "synthetic private text")
        Image.new("RGB", (8, 8)).save(buf, "PNG", pnginfo=metadata)
        response = io.BytesIO(buf.getvalue())
        response.headers = {"Content-Length": str(len(buf.getvalue()))}
        api.request.side_effect = None
        api.request.return_value = response
        result = recover(self.store, api, job)
        self.assertEqual(result, recover(self.store, api, job))
        self.assertEqual(api.request.call_count, 2)
        self.assertEqual(result[0]["kind"], "image")
        from director.storage import Assets
        with Image.open(Assets(self.store).path(result[0]["id"])) as image:
            self.assertNotIn("prompt", image.info)
        out = self.root / "export.json"
        self.store.export(out)
        self.assertNotIn("synthetic private text", out.read_text())
        self.assertNotIn("127.0.0.1", out.read_text())

    def test_rejects_non_loopback_and_unsafe_names(self):
        for url in ("https://127.0.0.1", "http://example.com", "http://x@localhost:8188"):
            with self.assertRaises(ValueError):
                Client(url, 1)
        for name in ("..", "C:bad", "dir/file.png", "dir\\file.png", "NUL.png"):
            with self.assertRaises(ValueError):
                component(name)
