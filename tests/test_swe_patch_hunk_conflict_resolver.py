"""Unit tests for swe-patch-hunk-conflict-resolver."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from swe_patch_hunk_conflict_resolver import (
    PatchConflictError,
    detect_hunk_conflicts,
    parse_unified_diff,
    resolve_agent_patches,
)
from swe_patch_hunk_conflict_resolver.cli import main as cli_main


class TestSwePatchHunkConflictResolver(unittest.TestCase):
    def test_disjoint_hunks_rebase_cleanly(self) -> None:
        diff_a = (
            "--- a/mod.py\n"
            "+++ b/mod.py\n"
            "@@ -1,2 +1,4 @@\n"
            " import sys\n"
            "+import os\n"
            "+import re\n"
            " x = 1\n"
        )
        diff_b = (
            "--- a/mod.py\n"
            "+++ b/mod.py\n"
            "@@ -10,2 +10,3 @@\n"
            " def f():\n"
            "+    return 42\n"
            "     pass\n"
        )
        res = resolve_agent_patches({"a": diff_a, "b": diff_b})
        self.assertTrue(res.clean)
        self.assertEqual(len(res.conflicts), 0)
        self.assertEqual(res.rebased_hunk_count, 1)
        self.assertIn("@@ -10,2 +12,3 @@", res.merged_diff)

    def test_identical_hunks_deduplicate(self) -> None:
        diff = (
            "--- a/cfg.py\n"
            "+++ b/cfg.py\n"
            "@@ -4,2 +4,3 @@\n"
            " TIMEOUT = 10\n"
            "+RETRIES = 3\n"
            " DEBUG = False\n"
        )
        res = resolve_agent_patches({"agent_1": diff, "agent_2": diff})
        self.assertTrue(res.clean)
        self.assertEqual(res.deduplicated_count, 1)
        self.assertEqual(res.merged_diff.count("+RETRIES = 3"), 1)

    def test_whitespace_equivalent_hunks_deduplicate(self) -> None:
        diff_1 = "--- a/x.py\n+++ b/x.py\n@@ -1,2 +1,2 @@\n def f():\n-    return  1\n+    return  2\n"
        diff_2 = "--- a/x.py\n+++ b/x.py\n@@ -1,2 +1,2 @@\n def f():\n-    return 1\n+    return 2\n"
        res = resolve_agent_patches({"a1": diff_1, "a2": diff_2})
        self.assertTrue(res.clean)
        self.assertEqual(res.deduplicated_count, 1)

    def test_semantic_overlap_detected_and_arbitrated(self) -> None:
        diff_a = "--- a/db.py\n+++ b/db.py\n@@ -5,3 +5,3 @@\n def conn():\n-    return 'sqlite'\n+    return 'postgres'\n pass\n"
        diff_b = "--- a/db.py\n+++ b/db.py\n@@ -5,3 +5,4 @@\n def conn():\n-    return 'sqlite'\n+    url = env('DB')\n+    return url\n pass\n"
        conflicts = detect_hunk_conflicts({"a": diff_a, "b": diff_b})
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0].conflict_type, "semantic_overlap")

        strict = resolve_agent_patches({"a": diff_a, "b": diff_b}, strategy="fail-on-overlap")
        self.assertFalse(strict.clean)
        self.assertEqual(strict.merged_diff, "")

        minimal = resolve_agent_patches({"a": diff_a, "b": diff_b}, strategy="prefer-minimal")
        self.assertFalse(minimal.clean)
        self.assertIn("postgres", minimal.merged_diff)

    def test_malformed_hunk_raises_patch_conflict_error(self) -> None:
        bad = "--- a/a.py\n+++ b/a.py\n@@ -1,5 +1,1 @@\n+only one\n"
        with self.assertRaises(PatchConflictError):
            parse_unified_diff(bad)

    def test_cli_demo_and_input_file(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli_main(["--demo"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertTrue(data["demo"])
        self.assertTrue(data["scenarios"]["disjoint_rebase"]["clean"])
        self.assertFalse(data["scenarios"]["semantic_clash"]["clean"])

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "patches.json"
            p.write_text(
                json.dumps({"a": "--- a/f.py\n+++ b/f.py\n@@ -1,1 +1,2 @@\n x = 1\n+y = 2\n"}),
                encoding="utf-8",
            )
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = cli_main(["--input", str(p)])
            self.assertEqual(rc2, 0)
            self.assertTrue(json.loads(buf2.getvalue())["clean"])
