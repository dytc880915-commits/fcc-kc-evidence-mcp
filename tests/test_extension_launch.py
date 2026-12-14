# SPDX-FileCopyrightText: 2026 dytc880915-commits
# SPDX-License-Identifier: GPL-3.0-only

import unittest
from pathlib import Path
import tempfile
from importlib.util import find_spec


class LaunchContract(unittest.TestCase):
    def test_default_is_loopback_and_lan_cannot_be_enabled_as_plain_http(self):
        self.assertIsNotNone(find_spec("extension_server.launch"),"standalone launcher not implemented")
        from extension_server.launch import parse
        p=parse([])
        self.assertEqual((p.bind,p.port),("127.0.0.1",19741))
        self.assertEqual(parse(["--root", "example"]).root, Path("example"))
        for opts in (["--bind","0.0.0.0"],["--port","9999"],["--lan"],
                     ["--bind","::"]):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                parse(opts)

    def test_pointer_without_valid_digest_is_rejected_before_db_open(self):
        from extension_server.launch import read_sealed_snapshot
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for invalid in ('null','-4','"bad"'):
                (root/"snapshot.json").write_text('{"version":"fixture","sha256":'+invalid+'}',encoding="utf8")
                with self.assertRaisesRegex(ValueError,"invalid_snapshot_pointer"):
                    read_sealed_snapshot(root)
