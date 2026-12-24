"""Synthetic Odoo payslip-line controls. No live employee data."""
import csv
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "reporting"))
import prepare_monthly_statutory as monthly

MONTH = date(2026, 12, 1)


def lines(ref="S1", end="2026-12-31", company="Demo", state="done",
          currency="TZS", member="M1", factor=1, amounts=None):
    if amounts is None:
        amounts = dict(TZ_GROSS=1000000, TZ_NSSF_EE=-100000, TZ_NSSF_ER=100000,
                       TZ_SDL=35000, TZ_PAYE=-103000, TZ_BASIC=1000000,
                       TZ_NET=797000, TZ_WCF=5000)
    return [[company, currency, end, state, ref, "E1", "=Demo", member, rule, value * factor]
            for rule, value in amounts.items()]


class PayrollFixture(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.source = Path(folder.name) / "lines.csv"
        self.output = Path(folder.name) / "schedule.xlsx"

    def export(self, rows):
        with self.source.open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(monthly.FIELDS)
            writer.writerows(rows)
        return self.source


class MonthlyControls(PayrollFixture):
    def read(self, rows):
        return monthly.read_payslips(self.export(rows), "Demo", MONTH)

    def test_source_to_workbook(self):
        rows = (lines() + lines("S2", state="paid") + lines("S3", factor=-1)
                + lines("S4", state="draft") + lines("S5", company="Other")
                + lines("S6", end="2026-11-30") + lines("S7", end="2025-12-31"))
        schedules = monthly.build_schedules(self.read(rows))
        monthly.write_report(self.output, "Demo", MONTH, schedules)
        book = load_workbook(self.output)
        self.addCleanup(book.close)
        control = dict(book["Control"].values)
        self.assertEqual([control[k] for k in ("Payslips", "Employees", "Exceptions")], [3, 1, 0])
        self.assertEqual([control[k] for k in ("Gross pay", "Employee NSSF", "Employer NSSF",
                                               "Total NSSF", "Employer SDL")],
                         [1000000, 100000, 100000, 200000, 35000])
        self.assertEqual(book["NSSF"]["G3"].value, 200000)
        self.assertEqual(book["SDL"]["D3"].value, 35000)
        self.assertEqual(book["NSSF"]["B2"].data_type, "s")
        with self.assertRaises(FileExistsError):
            monthly.write_report(self.output, "Demo", MONTH, schedules)

    def test_missing_and_conflicting_evidence(self):
        _, _, detail, *_, errors = monthly.build_schedules(self.read(lines(member="")[:3]))
        self.assertIsNone(detail[0][8])
        self.assertIn("TZ_SDL", str(errors))
        self.assertIn("membership", str(errors))
        errors = monthly.build_schedules(self.read(lines() + lines("S2", member="M2")))[-1]
        self.assertIn("Conflicting NSSF", str(errors))

    def test_reject_invalid_exports(self):
        for data, reason in [(lines() * 2, "duplicate"), (lines(currency="USD"), "TZS"),
                             (lines(state="draft"), "no confirmed"),
                             (lines(amounts={"TZ_GROSS": "NaN"}), "finite"),
                             (lines() + lines(member="M2"), "conflicting metadata")]:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                self.read(data)
