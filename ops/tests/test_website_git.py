import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import amber_sync as sync
import site_builder as site
import build_worker as worker
from test_sync import FakeAPI


@unittest.skipUnless(os.name == "posix" and shutil.which("git"), "requires the Linux website Git environment")
class WebsiteGitTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.upstream = self.root / "upstream"
        self.upstream.mkdir()
        self.env = {"PATH": "/usr/bin:/bin", "HOME": str(self.root), "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_CONFIG_GLOBAL": "/dev/null"}
        self.git("init", "--initial-branch=main", "--template=", "--object-format=sha1")
        self.git("config", "user.name", "Website Git fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        (self.upstream / "src").mkdir()
        (self.upstream / "src/download-catalog.json").write_text(json.dumps({
            product: {"repo": sync.PRODUCTS[product], "version": "3.0.1"} for product in ("AMBER", "AmberE")
        }))
        self.first = self.commit("first")
        self.second = self.commit("second")
        api = Mock()
        api.json.side_effect = AssertionError("website discovery must not use the GitHub REST API")
        self.engine = sync.Engine({"root": str(self.root / "mirror"), "reserve_bytes": 0, "build_budget_bytes": 0}, api)
        self.cache = self.engine.private / "cache" / "website.git"
        actual_command = site.command

        def local_fetch(argv, cwd, env=None, timeout=300):
            if argv[len(site.WEBSITE_GIT):len(site.WEBSITE_GIT) + 1] == ["fetch"]:
                self.assertEqual(argv[-2:], [site.WEBSITE_REMOTE, "+refs/heads/main:" + site.WEBSITE_FETCHED_MAIN])
                self.assertIn("protocol.allow=never", argv)
                self.assertIn("http.followRedirects=false", argv)
                self.assertIn("credential.helper=", argv)
                self.assertIn("fetch.fsckObjects=true", argv)
                self.assertEqual(env["GIT_TERMINAL_PROMPT"], "0")
                self.assertNotIn("GITHUB_TOKEN", env)
                self.assertNotIn("CREDENTIALS_DIRECTORY", env)
                argv = ["protocol.file.allow=always" if arg == "protocol.https.allow=always" else
                        self.upstream.as_uri() if arg == site.WEBSITE_REMOTE else arg for arg in argv]
            return actual_command(argv, cwd, env, timeout)

        override = patch.object(site, "command", side_effect=local_fetch)
        override.start()
        self.addCleanup(override.stop)

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.upstream, env=self.env,
                              check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, content):
        (self.upstream / "fixture.txt").write_text(content)
        self.git("add", ".")
        self.git("commit", "-m", content)
        return self.git("rev-parse", "HEAD")

    def test_fast_forward_archives_the_fetched_commit_and_keeps_cache_private(self):
        # A remote main advance during the build must not change the selected source.
        def build(engine, source, head):
            self.assertEqual(head, self.second)
            self.commit("third")
            self.assertEqual((source / "fixture.txt").read_text(), "second")
            static = engine.private / "staging" / ("f" * 32)
            static.mkdir()
            return static

        (self.engine.public / "sites" / self.first).mkdir()
        with patch.object(site, "active_pair", return_value=(self.first, None)), \
             patch("build_worker.request_build", side_effect=build), patch.object(site, "publish_site") as publish:
            site.sync_website(self.engine)
        self.assertEqual(publish.call_args.args[-1], self.second)
        self.assertEqual(self.cache.stat().st_mode & 0o777, 0o700)
        self.engine.api.json.assert_not_called()

    def test_unchanged_head_still_fetches_without_invoking_a_build(self):
        with patch.object(site, "active_pair", return_value=(self.second, None)), \
             patch.object(site, "validate_static") as check, patch("build_worker.request_build") as build:
            site.sync_website(self.engine)
        check.assert_called_once_with(self.engine.public / "sites" / self.second)
        build.assert_not_called()
        self.assertTrue(self.cache.is_dir())
        self.assertFalse(list((self.engine.private / "staging").iterdir()))

    def test_rewind_and_divergence_refuse_publication(self):
        site.fetch_website_main(self.engine)  # Keep the currently deployed commit for both proofs.
        self.git("reset", "--hard", self.first)
        with patch.object(site, "active_pair", return_value=(self.second, None)), \
             patch.object(site, "switch") as switch, patch("build_worker.request_build") as build:
            for shape in ("rewind", "divergent"):
                with self.subTest(shape=shape):
                    if shape == "divergent":
                        self.commit("divergent")
                    with self.assertRaisesRegex(sync.SyncError, "WEBSITE_MAIN_REWIND_OR_DIVERGENCE"):
                        site.sync_website(self.engine)
        switch.assert_not_called()
        build.assert_not_called()

    def test_unknown_deployed_commit_fails_closed(self):
        with patch.object(site, "active_pair", return_value=("0" * 40, None)), \
             patch.object(site, "switch") as switch, patch("build_worker.request_build") as build:
            with self.assertRaisesRegex(sync.SyncError, "WEBSITE_MAIN_ANCESTRY_UNVERIFIED"):
                site.sync_website(self.engine)
        switch.assert_not_called()
        build.assert_not_called()

    def test_fetch_failure_cannot_use_a_stale_cached_ref(self):
        site.fetch_website_main(self.engine)
        self.upstream.rename(self.root / "offline-upstream")
        with patch.object(site, "active_pair", return_value=(self.first, None)), \
             patch.object(site, "switch") as switch, patch("build_worker.request_build") as build:
            with self.assertRaisesRegex(sync.SyncError, "BUILD_COMMAND_FAILED"):
                site.sync_website(self.engine)
        switch.assert_not_called()
        build.assert_not_called()

    def run_site_cli(self):
        requests = self.root / "build-requests"
        results = self.root / "build-results"
        requests.mkdir(exist_ok=True)
        results.mkdir(exist_ok=True)
        activation = self.root / "activation.json"
        sync.atomic_json(activation, {"base_commit": "8adb58a7a3dd1f169ed4977a62404e30a84ed01e",
                                     "server_patch_sha256": "a" * 64, "legacy_backup_sha256": "b" * 64,
                                     "patch_reconciled": True, "nginx_checked": True})
        config = self.root / "mirror-config.json"
        sync.atomic_json(config, {**self.engine.config, "activation_receipt": str(activation),
                                  "builder_requests": str(requests), "builder_results": str(results)})
        api = FakeAPI()
        api.add("AMBER", "3.0.1")
        api.add("AmberE", "3.0.1")

        def complete_worker():
            request = json.loads((requests / "request.json").read_text())
            job = results / request["id"]
            static = job / "site"
            static.mkdir(parents=True)
            (static / "index.html").write_text("<p>" + request["commit"] + "</p>")
            sync.atomic_json(job / "result.json", {
                "schema": 2, "id": request["id"], "commit": request["commit"], "ok": True,
                "pins": request["pins"], "files": worker.static_hashes(static),
                "network": {
                    "install": {"phase": "install", "namespace": "net:[1]", "direct_network_blocked": True,
                                "registry_proxy": "registry.npmjs.org:443"},
                    "build": {"phase": "offline", "namespace": "net:[2]", "direct_network_blocked": True,
                              "ip_socket_families_blocked": True, "proxy_mounted": False},
                },
            })
            return "inactive"

        # Simulate the isolated worker process only. The CLI runs the real
        # request, receipt acceptance, copy, cutover and scheduled retention.
        with patch.object(sync, "GitHub", return_value=api), \
             patch.object(worker, "service_state", side_effect=complete_worker), \
             patch.object(sys, "argv", ["amber_sync.py", "--config", str(config), "run"]):
            exit_code = sync.main()
        status = json.loads((self.engine.private / "status.json").read_text())
        return exit_code, status["components"]

    def test_timer_reclaims_only_its_completed_build_inputs(self):
        staging = self.engine.private / "staging"
        exit_code, components = self.run_site_cli()
        self.assertEqual(exit_code, 0)
        self.assertTrue(components["website"]["ok"])
        self.assertEqual(components["cleanup"]["outcome"], "no_candidates")
        self.assertEqual(list(staging.iterdir()), [])
        self.assertEqual(site.active_pair(self.engine), (self.second, None))

        unknown = staging / ("e" * 32)
        unknown.mkdir()
        (unknown / "unknown.txt").write_text("keep")
        third = self.commit("third")
        exit_code, components = self.run_site_cli()
        self.assertEqual(exit_code, 0)
        self.assertEqual(site.active_pair(self.engine), (third, self.second))
        self.assertEqual(list(staging.iterdir()), [unknown])
        self.assertEqual((unknown / "unknown.txt").read_text(), "keep")
        self.assertEqual(components["cleanup"]["code"], "STAGING_REVIEW_REQUIRED")
        rollback = self.engine.public / "sites" / self.second / "index.html"
        self.assertEqual(rollback.read_text(), "<p>" + self.second + "</p>")

    def test_timer_retains_inputs_after_failed_cutover_and_during_recovery(self):
        staging = self.engine.private / "staging"
        with patch.object(site, "switch", side_effect=sync.SyncError("SYNTHETIC_CUTOVER_FAILURE")):
            exit_code, components = self.run_site_cli()
        self.assertEqual(exit_code, 1)
        self.assertEqual(components["website"]["code"], "SYNTHETIC_CUTOVER_FAILURE")
        retained = set(staging.iterdir())
        self.assertEqual(len(retained), 2)
        self.assertEqual(site.active_pair(self.engine), (None, None))

        exit_code, components = self.run_site_cli()
        self.assertEqual(exit_code, 0)
        self.assertEqual(site.active_pair(self.engine), (self.second, None))
        self.assertEqual(set(staging.iterdir()), retained)
        self.assertEqual(components["cleanup"]["code"], "STAGING_REVIEW_REQUIRED")

    def test_post_publication_cleanup_refuses_a_replaced_stage(self):
        staging = self.engine.private / "staging"
        original = staging / ("f" * 32)
        original.mkdir()
        identity = site.website_staging_identity(self.engine, original)
        displaced = staging / ("b" * 32)
        original.rename(displaced)
        original.mkdir()
        (original / "replacement").write_text("keep")
        with patch.object(site, "log") as log:
            site.clear_published_website_staging(self.engine, original, identity)
        self.assertEqual((original / "replacement").read_text(), "keep")
        self.assertTrue(displaced.is_dir())
        self.assertEqual(log.call_args.kwargs["code"], "WEBSITE_STAGING_IDENTITY_CHANGED")

    def test_paused_rollback_does_not_fetch(self):
        self.engine.state["website"] = {"paused": True}
        with patch.object(site, "fetch_website_main") as fetch:
            with self.assertRaisesRegex(sync.SyncError, "WEBSITE_PAUSED_AFTER_ROLLBACK"):
                site.sync_website(self.engine)
        fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
