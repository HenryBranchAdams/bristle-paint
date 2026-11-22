"""Exercise failure reporting against an actually damaged copy of a committed frame."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import evaluate as ev


class NativeCases(unittest.TestCase):
    def test_corrupt_knife_frame(self):
        case = next(c for c in ev.REGISTRY["cases"] if c["id"] == "native-wire")
        # Use a disposable input; keep the original conformance oracle and decoder.
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            knife = root / "knife.brsl"
            source = next(p for p in case["inputs"] if p.endswith("/knife.brsl"))
            data = bytearray((ev.ROOT / source).read_bytes())
            data[-1] ^= 1
            knife.write_bytes(data)
            damaged = dict(case, inputs=[str(knife) if p == source else p for p in case["inputs"]])
            out = root / "run"
            with patch.dict(ev.REGISTRY, cases=[damaged]):
                self.assertTrue(ev.run(out, "native-wire"))
            receipt = ev.read_receipt(out)["cases"][0]
            self.assertEqual(receipt["status"], "fail")
            self.assertIn("frame='knife'", receipt["reason"])
            self.assertIn(ev.sha(data), (out / "native-wire/1.stderr").read_text())
            self.assertEqual(receipt["artifacts"]["wire/knife.brsl"], ev.sha(data))
            self.assertIn("frame='knife'", (out / "report.md").read_text())
