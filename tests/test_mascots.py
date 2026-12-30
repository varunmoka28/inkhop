"""Checks for the optional notification gallery. No network access required."""
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from market.mascots import prepare


class MascotPackTest(unittest.TestCase):
    def test_untrusted_zip_is_rejected_before_extraction(self):
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder, "pack.zip")
            with ZipFile(archive, "w") as z:
                z.writestr("manifest.json", "{}")
            with self.assertRaisesRegex(ValueError, "mascots-v1.0.0"):
                prepare.prepare(archive, Path(folder, "pack"))
            self.assertFalse(Path(folder, "pack").exists())
