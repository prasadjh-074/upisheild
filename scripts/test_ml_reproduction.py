import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import reproduce_card_study
from verify_ml_artifacts import CARD, read, verify, verify_files, verify_published


class ReproductionTests(unittest.TestCase):
    @unittest.skipUnless((CARD / "verification.json").is_file(), "This check requires the private experiment evidence.")
    def test_published_checksums(self):
        verify_published()

    def test_hash_verification_fails_on_changed_or_missing_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp) / "input"
            digest = hashlib.sha256(b"expected").hexdigest()
            file.write_bytes(b"expected")
            verify(file, digest)
            file.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                verify(file, digest)
            with self.assertRaises(FileNotFoundError):
                verify(file.with_name("missing"), digest)

    def test_manifest_cannot_reference_an_external_file(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp) / "workspace"
            workspace.mkdir()
            (workspace / "escape").symlink_to(Path(temp) / "outside")
            for name in ("../outside", "escape"):
                with self.subTest(name=name), self.assertRaisesRegex(ValueError, "escapes"):
                    verify_files(workspace, {name: "unused"})

    def test_card_workspace_requires_private_permissions_and_location(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve() / "checkout"
            root.mkdir(mode=0o700)
            work = Path(temp) / "private work"
            work.mkdir(mode=0o700)
            alias = root / "alias"
            alias.symlink_to(work, target_is_directory=True)
            with patch.object(reproduce_card_study, "ROOT", root):
                self.assertEqual(reproduce_card_study.private_work(alias), work.resolve())
                with self.assertRaisesRegex(ValueError, "outside the checkout"):
                    reproduce_card_study.private_work(root)
                with self.assertRaisesRegex(ValueError, "outside the checkout"):
                    reproduce_card_study.private_work(root.parent)
                work.chmod(0o755)
                with self.assertRaisesRegex(ValueError, "mode 0700"):
                    reproduce_card_study.private_work(work)

    @unittest.skipUnless((CARD / "verification.json").is_file(), "This check requires the private card study.")
    def test_card_staging_preserves_archived_bytes_and_excludes_results(self):
        with tempfile.TemporaryDirectory() as temp:
            stage = Path(temp) / "source"
            before = os.umask(0o077)
            try:
                reproduce_card_study.copy_sources(stage)
            finally:
                os.umask(before)
            script = stage / reproduce_card_study.STUDY
            verify(script, read(CARD / "verification.json")["artifacts_sha256"]["study.py"])
            self.assertFalse(script.with_name("registration.json").exists())
            self.assertFalse(script.with_name("confirmation_results.json").exists())


if __name__ == "__main__":
    unittest.main()
