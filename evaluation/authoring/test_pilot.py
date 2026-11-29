"""Explicit native integration checks. Invoke directly from the repository root."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import jsonschema
import pilot

HERE = Path(__file__).resolve().parent
CONTROL = HERE / "controls"


class PilotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cohort = self.root / "attempts"

    def attempt(self, driver, task="band-release", config=None, data=None):
        config = config or CONTROL / "config.json"
        process = subprocess.run([sys.executable, HERE/"pilot.py", "run", self.cohort, task,
                                  config, driver], input=data, capture_output=True, text=True)
        folder = Path(process.stdout.splitlines()[0])
        receipt = pilot.read(folder/"receipt.json")
        jsonschema.validate(pilot.read(folder/"result.json"), pilot.read(HERE.parent/"result.schema.json"))
        return folder, receipt

    def test_task_menu_without_site_packages(self):
        menu = subprocess.run([sys.executable, "-I", "-S", HERE/"pilot.py", "run", "--help"],
                              text=True, capture_output=True, check=True)
        for task in (HERE/"tasks").glob("*.json"):
            self.assertIn(task.stem, menu.stdout)

    def test_repeats_preservation_and_seal(self):
        first, a = self.attempt(CONTROL/"driver.py")
        second, b = self.attempt(CONTROL/"driver.py")
        _, damaged = self.attempt(CONTROL/"damaged-entrance.py")
        self.assertEqual((a["status"], b["status"], damaged["status"]), ("complete", "complete", "failed"))
        self.assertNotEqual(first, second)
        self.assertNotEqual(a["assignment"], b["assignment"])
        self.assertEqual(a["final_revision_id"], b["final_revision_id"])
        self.assertFalse(damaged["checks"]["preserved_rgb"])
        self.assertFalse(damaged["checks"]["preserved_height"])
        self.assertTrue(damaged["checks"]["tail_lowered"])
        summary = pilot.summarize(self.cohort)
        self.assertTrue(summary["pin_compatible"])
        self.assertEqual(sorted(g["n"] for g in summary["groups"]), [1,2])
        self.assertEqual(a["usage"]["author_requests"],3)
        self.assertIsNone(a["usage"]["tokens"])
        (first/"after.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "evidence changed"):
            pilot.summarize(self.cohort)

    def test_crash_and_interrupted_registration(self):
        driver = self.root/"abort.py"
        driver.write_text("import sys\nopen('usage.json','w').write('{\"tokens\":17}')\nsys.exit(3)")
        folder, failed = self.attempt(driver)
        self.assertEqual(failed["status"],"error")
        self.assertEqual(failed["driver_exit"],3)
        self.assertEqual(failed["usage"]["tokens"],17)
        self.assertTrue((folder/"artist/painting.sqlite").exists())
        (self.cohort/"interrupted").mkdir()
        report = pilot.summarize(self.cohort)
        self.assertFalse(report["pin_compatible"])
        self.assertEqual(sum(g["n"] for g in report["groups"]),2)

    def test_original_manual_protocol(self):
        config = pilot.read(CONTROL/"config.json")
        config.update(journal="painting.sqlite", prompt="Synthetic protocol test.")
        f = self.root/"config.json"
        f.write_text(json.dumps(config))
        # Deliberately send a malformed request and recover in the same session.
        requests = ['invalid', '{"op":"load","id":"a","brush":"flat","amount":0.9,"color":"#555555"}',
                    '{"op":"stroke","id":"b","brush":"flat","points":[[0,20,20,0.5,90],[140,65,35,0.6,90]],"preview":false}',
                    '{"op":"observe","view_divisor":4}',
                    '{"op":"stroke","id":"c","brush":"flat","points":[[0,35,10,0.7,90],[140,35,50,0.7,90]],"preview":false}']
        _, row = self.attempt(HERE/"manual.py","mist",f,"\n".join(requests)+"\n")
        self.assertEqual(row["status"],"complete",row)
        self.assertEqual(row["usage"]["protocol_or_command_errors"],1)
        self.assertEqual(row["artistic_result"],"unreviewed")


if __name__ == "__main__":
    unittest.main()
