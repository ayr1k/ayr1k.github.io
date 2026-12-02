from copy import deepcopy
from pathlib import Path
import os
import unittest

import amber_sync as sync
import test_sync
from audit_staging_duplicates import classify, ready_records, transaction_metadata


class StagingDuplicatesTests(unittest.TestCase):
    def setUp(self):
        self.scratch = test_sync.SyncTests()
        self.scratch.setUp()
        self.addCleanup(self.scratch.tearDown)
        self.engine = self.scratch.engine
        self.root = self.scratch.root
        self.scratch.add_sync("AmberLink", "3.0.1")
        self.ready = list(ready_records(self.engine.state))
        self.public = self.root / "public/mirror/amberlink/3.0.1"
        self.stage = self.root / "private/staging" / ("a" * 32)
        self.stage.mkdir()
        self.asset = "AmberLink-3.0.1-Android.apk"
        (self.stage / self.asset).write_bytes((self.public / self.asset).read_bytes())

    def classify(self, refs=""):
        return classify(self.engine, self.stage, self.root.stat().st_dev, self.ready, refs, set())["outcome"]

    def test_partial_duplicate_from_single_verified_ready_record(self):
        originals = {p.name: p.read_bytes() for p in self.stage.iterdir()}
        self.assertEqual(self.classify(), "duplicate_for_operator_review")
        self.assertEqual({p.name: p.read_bytes() for p in self.stage.iterdir()}, originals)

    def test_same_size_corruption_is_kept(self):
        path = self.stage / self.asset
        path.write_bytes(b"x" * path.stat().st_size)
        self.assertEqual(self.classify(), "keep_missing_or_ambiguous_match")

    def test_mismatched_live_ready_bytes_are_kept(self):
        (self.public / self.asset).write_bytes(b"bad")
        self.assertEqual(self.classify(), "keep_inventory_requires_review")

    def test_unknown_nested_file_is_kept(self):
        (self.stage / "build").mkdir()
        self.assertEqual(self.classify(), "keep_inventory_requires_review")

    def test_hard_link_is_kept(self):
        stage_file = self.stage / self.asset
        stage_file.unlink()
        os.link(self.public / self.asset, stage_file)
        self.assertEqual(self.classify(), "keep_inventory_requires_review")

    def test_transaction_reference_and_unknown_transaction_state_are_kept(self):
        self.assertEqual(self.classify("path-prefix/" + self.stage.name), "keep_transaction_review_required")
        self.assertEqual(self.classify(None), "keep_transaction_review_required")

    def test_conflicting_build_job_is_unresolved(self):
        cfg = deepcopy(self.scratch.config)
        for name in ("builder_requests", "builder_results"):
            path = self.root / name
            path.mkdir()
            cfg[name] = str(path)
        sync.atomic_json(self.root / "private/status.json", {"schema": 1})
        sync.atomic_json(Path(cfg["builder_requests"]) / "request.json",
                         {"schema": 2, "id": "a" * 32, "commit": "b" * 40})
        with self.assertRaises(OSError):
            transaction_metadata(cfg, self.engine)
        sync.atomic_json(Path(cfg["builder_results"]) / (("a" * 32) + "/result.json"),
                         {"schema": 2, "id": "a" * 32, "commit": "b" * 40, "ok": True})
        self.assertIn(self.stage.name, transaction_metadata(cfg, self.engine))


if __name__ == "__main__":
    unittest.main()
