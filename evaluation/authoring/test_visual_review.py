"""Opt-in integration test using a fresh cohort on the current native build."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import visual_review as bridge
from pilot import HERE, digest, files, read, save

def exercise(packet, proof):
    """Exercise public tally with a labeled synthetic ballot outside the human round."""
    proof.mkdir()
    reveal = read(packet / "reveal.json")
    pair = reveal["pairs"]["pair-001"]
    if pair["changed_image_sites"] != {"overview":0, "rake":0, "detail":0}:
        raise AssertionError("controlled repeats produced different images")
    ballot = read(packet / "review/ballot.json")
    ballot["reviewer"] = "synthetic-contract-control"
    for row in ballot["rows"]:
        row.update(choice="tie", reason="Synthetic tally test. The two registered tail details are pixel-identical.")
    save(proof / "synthetic-ballot.json", ballot)
    subprocess.run([sys.executable, HERE.parent/"visual_cases.py", "tally", packet, proof/"synthetic-tally.json",
                    proof/"synthetic-ballot.json"], check=True)
    result = read(proof/"synthetic-tally.json")
    assert result["reviewers"] == 1 and len(result["judgments"]) == len(ballot["rows"])
    assert all(j["outcome"] == "tie" for j in result["judgments"])
    assert read(packet/"results.json")["reviewers"] == 0


class Handoff(unittest.TestCase):
    def test_controlled_receipts(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            cohort, packet = root/"acceptance", root/"packet"
            controls = HERE / "controls"
            attempts = []
            for driver, status in (
                ("driver.py", "complete"),
                ("driver.py", "complete"),
                ("damaged-entrance.py", "failed"),
                ("interrupted.py", "error"),
            ):
                result = subprocess.run(
                    [sys.executable, HERE / "pilot.py", "run", cohort, "band-release",
                     controls / "config.json", controls / driver],
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(result.returncode, int(status != "complete"), result.stderr)
                attempt = Path(result.stdout.splitlines()[0])
                self.assertEqual(read(attempt / "receipt.json")["status"], status)
                attempts.append(attempt.name)
            first, second = attempts[:2]
            original = files(cohort)
            bridge.bridge(cohort,first,second,packet)
            self.assertEqual(original,files(cohort))
            evidence = read(packet/"comparison.json")
            self.assertEqual(sorted(v for g in evidence["cohort"]["groups"] for _,v in g["attempts"]),
                             ["complete","complete","error","failed"])
            for attempt in read(packet/"reveal.json")["pairs"]["pair-001"]["evidence"]:
                receipt = read(cohort/attempt["attempt"]/"receipt.json")
                self.assertEqual(attempt["journal_revision_id"], receipt["final_revision_id"])
                self.assertNotEqual(attempt["revision_id"], attempt["journal_revision_id"])
            public = (packet/"review/packet.json").read_text() + (packet/"review/index.html").read_text()
            for label in [first,second,"scripted-control","candidate_side","complete workflow","deterministic-python"]:
                self.assertNotIn(label,public)
            self.assertIn("Preserve its entrance",public)
            exercise(packet,root/"proof")
            (packet/"review/pair-001-left-rake.png").write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError,"image differs"):
                bridge.visual.tally(packet,[root/"proof/synthetic-ballot.json"],root/"invalid.json")
            with self.assertRaisesRegex(ValueError,"distinct"):
                bridge.bridge(cohort,first,first,root/"duplicate")
            with self.assertRaisesRegex(ValueError,"outside"):
                bridge.bridge(cohort,first,second,cohort/"packet")
            # Construct an internally sealed but incompatible copy for a negative test.
            path = cohort/second/"receipt.json"
            row = read(path)
            row["pins"]["guide_sha256"] = "0" * 64
            save(path, row)
            (cohort/second/"seal.sha256").write_text(digest(path) + "\n")
            with self.assertRaisesRegex(ValueError,"different task, budget, engine, or renderer pins"):
                bridge.bridge(cohort,first,second,root/"incompatible")
            self.assertFalse((root/"incompatible").exists())
            (cohort/first/"after.zip").write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError,"evidence changed"):
                bridge.bridge(cohort,first,second,root/"bad")
            self.assertFalse((root/"bad").exists())


if __name__ == "__main__":
    unittest.main()
