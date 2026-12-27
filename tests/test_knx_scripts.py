"""Tests without KNX hardware or XKNX Editor: a simulated editor answers the scripts."""
import csv
import io
import json
import re
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import ebelong_rf_integrate as rf  # noqa: E402
import kinetic_switch as ks  # noqa: E402
import knx_device_integrate as kd  # noqa: E402


class FakeEditor:
    """Answers the read calls; any attempt to change something fails the test."""

    def __init__(self, slots=()):
        self.params = []
        for slot, switch_id, key_value in slots:
            for table, value in ((rf.ENABLE, "1"), (rf.SWITCH_ID, switch_id), (rf.KEY_VALUE, str(key_value))):
                self.params.append({"ref_id": rf.pref(table[slot]), "value": value})

    def call(self, tool, **args):
        if tool == "project_list_parameters":
            return {"items": self.params}
        if tool == "project_list_group_addresses":
            return {"items": [], "not_found": args["group_addresses"]}
        if tool in ("project_list_com_objects", "project_list_devices", "project_list_group_ranges"):
            return {"items": []}
        raise AssertionError(f"dry run must not call {tool}")


def add(slots, **options):
    args = dict(switch_id="5E6F0B0202", button1="A1", button2="B1", status1=None, status2=None,
                replace=False, dry_run=True, program=False, watch=0)
    args.update(options)
    out = io.StringIO()
    with redirect_stdout(out):
        ks.do_add(FakeEditor(slots), SimpleNamespace(**args), ks.load_targets())
    return [(int(s), int(kv), ga) for s, kv, ga in
            re.findall(r"slot +(\d+)  KV (\d).*?switch (\S+)", out.getvalue())]


class KineticSwitchTest(unittest.TestCase):
    LAB = [(1, "1A2B0B0202", 2), (2, "1A2B0B0202", 1), (3, "3C4D0B0202", 2), (4, "3C4D0B0202", 1)]

    def test_button_2_gets_the_lower_slot(self):
        self.assertEqual(add(self.LAB), [(5, 2, "0/0/2"), (6, 1, "0/0/1")])

    def test_one_button_switch_uses_one_slot(self):
        self.assertEqual(add(self.LAB, button2=None), [(5, 1, "0/0/1")])

    def test_existing_switch_needs_replace(self):
        with self.assertRaises(SystemExit):
            add(self.LAB, switch_id="1A2B0B0202")
        self.assertEqual(add(self.LAB, switch_id="1A2B0B0202", replace=True), [(1, 2, "0/0/2"), (2, 1, "0/0/1")])

    def test_full_coupler_is_refused(self):
        with self.assertRaises(SystemExit):
            add([(s, f"{s:010X}", 1) for s in range(1, 20)])


class ProjectFilesTest(unittest.TestCase):
    def setUp(self):
        with open(ROOT / "ets" / "group_addresses.csv", encoding="utf-8", newline="") as fh:
            self.addresses = {row["Address"] for row in csv.DictReader(fh, delimiter=";")}

    def test_rf_example_is_valid(self):
        cfg = rf.load_config(str(SCRIPTS / "inputs" / "rf_coupler_example.json"))
        for key in cfg["keys"]:
            self.assertIn(key["switch_ga"], self.addresses)
            self.assertIn(key["status_ga"], self.addresses)

    def test_every_target_exists_in_the_ets_file(self):
        for target in ks.load_targets().values():
            self.assertIn(target["switch"], self.addresses)
            self.assertIn(target["status"], self.addresses)

    def test_home_assistant_uses_known_addresses(self):
        for name in ("knx.yaml", "automations.yaml"):
            text = (ROOT / "home_assistant" / name).read_text(encoding="utf-8")
            used = set(re.findall(r"\b\d+/\d+/\d+\b", text))
            self.assertTrue(used)
            self.assertEqual(used - self.addresses, set())

    def test_wired_device_dry_run_changes_nothing(self):
        for name in ("tas86_bedroom.json", "tas86_living_room.json"):
            path = str(SCRIPTS / "inputs" / name)
            original, kd.write_home_assistant = kd.write_home_assistant, lambda *a: None
            out = io.StringIO()
            try:
                with redirect_stdout(out):
                    kd.apply(FakeEditor(), path, True, False, 0)
            finally:
                kd.write_home_assistant = original
            self.assertIn("nothing was changed", out.getvalue())
            self.assertIn("object 0 -> 2/0/1  (sends)", out.getvalue())
            json.loads(Path(path).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
