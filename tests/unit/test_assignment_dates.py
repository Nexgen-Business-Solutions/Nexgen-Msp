"""The actual status resolver, with only Frappe's date utility replaced."""

import datetime
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch


class AssignmentDatesTests(unittest.TestCase):
    def setUp(self):
        fake = types.ModuleType("frappe")
        fake.utils = types.SimpleNamespace(
            getdate=lambda value: datetime.date.fromisoformat(value) if isinstance(value, str) else value,
            today=lambda: "2026-12-30",
        )
        self.environment = patch.dict(sys.modules, {"frappe": fake})
        self.environment.start()
        self.addCleanup(self.environment.stop)
        path = Path(__file__).resolve().parents[2] / "nexgen_msp/utils/assignments.py"
        spec = importlib.util.spec_from_file_location("assignment_dates_under_test", path)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)

    def test_future_resume_remains_suspended_today(self):
        pauses = [{"suspended_on": "2026-12-01", "resumed_on": "2027-01-04"}]
        self.assertEqual(self.module.status_as_of("Active", None, pauses), "Suspended")

    def test_resume_day_is_active_and_previous_day_is_paused(self):
        pauses = [{"suspended_on": "2026-12-01", "resumed_on": "2027-01-04"}]
        self.assertEqual(self.module.status_as_of("Active", None, pauses, "2027-01-03"), "Suspended")
        self.assertEqual(self.module.status_as_of("Active", None, pauses, "2027-01-04"), "Active")

    def test_scheduled_suspend_and_end_still_resolve_as_of_today(self):
        pauses = [{"suspended_on": "2027-01-02", "resumed_on": None}]
        self.assertEqual(self.module.status_as_of("Suspended", None, pauses), "Active")
        self.assertEqual(self.module.status_as_of("Ended", "2027-01-08", pauses), "Active")
        self.assertEqual(self.module.status_as_of("Ended", "2027-01-08", pauses, "2027-01-05"), "Suspended")
        self.assertEqual(self.module.status_as_of("Ended", "2027-01-08", pauses, "2027-01-09"), "Ended")


if __name__ == "__main__":
    unittest.main()
