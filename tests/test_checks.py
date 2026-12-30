"""Quick tests without real satellite data: python -m unittest discover tests"""
import io
import json
import struct
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import elektro_l3_destripe as d


def fake(folder, satellite="ELEKTRO-L", size=(d.WIDTH, d.HEIGHT), depth=16):
    """Folder with valid names, but PNG files that consist of a header only."""
    for half in (1, 2):
        (folder / f"MSUGS_VIS{half}").mkdir(parents=True)
        (folder / f"MSUGS_VIS{half}" / "product.cbor").write_bytes(b"x")
    for half, channel in d.images():
        d.image_path(folder, half, channel).write_bytes(
            b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sIIBBBBB", 13, b"IHDR", *size, depth, 0, 0, 0, 0))
    (folder / "dataset.json").write_text(json.dumps({"satellite": satellite}))


class Checks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.rec = self.base / "reception"

    def run_main(self, *args):
        err = io.StringIO()
        with mock.patch.object(sys, "argv", ["x", str(self.rec), *map(str, args)]), redirect_stderr(err), redirect_stdout(io.StringIO()):
            code = d.main()
        self.assertEqual(sorted(p.name for p in self.base.iterdir()), self.before)
        return code, err.getvalue()

    def refused(self, text, *args):
        self.before = sorted(p.name for p in self.base.iterdir())
        code, err = self.run_main(*args)
        self.assertEqual(code, d.EXIT_ERROR)
        self.assertIn(text, err)

    def test_missing_files(self):
        self.rec.mkdir()
        self.refused("File not found")

    def test_other_satellite(self):
        fake(self.rec, satellite="ELEKTRO-L2")
        self.refused("ELEKTRO-L2")

    def test_wrong_size(self):
        fake(self.rec, size=(6004, 9000))
        self.refused("expected 6004 x 17200")

    def test_wrong_depth(self):
        fake(self.rec, depth=8)
        self.refused("16-bit")

    def test_damaged_image(self):
        fake(self.rec)
        self.refused("damaged or incomplete")

    def test_existing_output(self):
        fake(self.rec)
        (self.base / "out").mkdir()
        self.refused("already exists", self.base / "out")

    def test_output_inside_reception(self):
        fake(self.rec)
        self.refused("outside", self.rec / "out")

    def test_missing_aligner(self):
        fake(self.rec)
        self.refused("Aligner not found", "--aligner", self.base / "nothing")

    def test_formula_and_protected_pixels(self):
        offset, black, gain = d.load_tables()[1, 1]
        rng = np.random.default_rng(1)
        raw = np.zeros((d.HEIGHT, d.WIDTH), np.uint16)
        raw[:1024] = rng.integers(0, 1024, (1024, d.WIDTH), dtype=np.uint16) * 64
        out = d.correct(raw, offset, black, gain)
        self.assertTrue((out[:512] == raw[:512]).all())
        keep = (raw == 0) | (raw == d.SATURATED)
        self.assertTrue((out[keep] == raw[keep]).all())
        want = np.clip((black + (raw[512:1024] / 64 - black - offset) / gain) * 64, 1, 65471)
        self.assertLessEqual(abs(out[512:1024] - want)[~keep[512:1024]].max(), 0.6)


if __name__ == "__main__":
    unittest.main()
