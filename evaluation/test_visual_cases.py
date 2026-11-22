import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image
import evaluate as ev
import visual_cases as visual


class VisualCases(unittest.TestCase):
    def test_real_capture_and_mismatched_registration(self):
        from dataclasses import replace
        from native_surface import decode

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertFalse(ev.run(root / "run", "visual-tools"))
            receipt = ev.read_receipt(root / "run")
            record = receipt["cases"][0]
            self.assertEqual(
                record["input_sha256"], record["workload"]["source_sha256"]
            )
            wire = root / "run/visual-tools/4.brsl"
            surface = decode(wire.read_bytes())
            self.assertEqual(surface.layout.pitch_um, 100)
            moved = replace(
                surface, layout=replace(surface.layout, view=(1, 0, 159, 150))
            )
            with self.assertRaisesRegex(ValueError, "registration"):
                visual.snapshots_match(surface, moved)
            wire.write_bytes(wire.read_bytes()[:-1])
            with self.assertRaisesRegex(ValueError, "rejected receipts"):
                visual.packet(root / "run", root / "run", root / "comparison", None)
            with self.assertRaisesRegex(ValueError, "single frozen"):
                visual.packet(
                    root / "run", root / "other", root / "renderer", None, flat=True
                )

    def test_anonymity_disagreement_and_integrity(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            review = root / "review"
            review.mkdir()
            stems = [root / "baseline", root / "candidate"]
            for stem in stems:
                for view in ("overview", "rake", "detail"):
                    Image.new("RGB", (8, 8), "tan").save(
                        stem.with_suffix(f".{view}.png")
                    )
            case = dict(
                case="visual-test",
                revision=4,
                split="holdout",
                intent="Test marks",
                painting=False,
            )
            visual.make_review(
                [(case, stems)], review, root, "fixed-actions", [], False
            )
            blank = json.loads((review / "ballot.json").read_bytes())
            key = json.loads((root / "reveal.json").read_bytes())["pairs"]["pair-001"]
            self.assertEqual(key["changed_image_sites"]["rake"], 0)
            for secret in ("baseline", "candidate", "visual-test", "holdout"):
                self.assertNotIn(secret, (review / "index.html").read_text())
                self.assertNotIn(secret, json.dumps(blank))
            paths = []
            for reviewer, choice in (("r1", "left"), ("r2", "right")):
                blank["reviewer"] = reviewer
                for row in blank["rows"]:
                    row.update(choice=choice, reason="Left edge of the stroke.")
                path = root / reviewer
                ev.save(path, blank)
                paths.append(path)
            out = root / "votes.json"
            visual.tally(root, paths, out)
            result = json.loads(out.read_bytes())
            self.assertEqual(result["reviewers"], 2)
            votes = [
                r["outcome"]
                for r in result["judgments"]
                if r["dimension"] == "material"
            ]
            self.assertCountEqual(votes, ["win", "loss"])
            self.assertEqual(
                votes[0], "win" if key["candidate_side"] == "left" else "loss"
            )
            with self.assertRaises(FileExistsError):
                visual.tally(root, paths, out)
            with self.assertRaisesRegex(ValueError, "duplicate reviewer"):
                visual.tally(root, [paths[0], paths[0]], root / "dup")
            blank["rows"].pop()
            ev.save(paths[1], blank)
            with self.assertRaisesRegex(ValueError, "incomplete ballot"):
                visual.tally(root, paths, root / "incomplete")
            next(review.glob("*.png")).write_bytes(b"edited")
            with self.assertRaisesRegex(ValueError, "image differs"):
                visual.tally(root, paths, root / "changed")
