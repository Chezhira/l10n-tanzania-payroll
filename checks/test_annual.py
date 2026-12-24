"""Reconcile yearly PAYE with monthly and employee detail."""
from openpyxl import load_workbook

from test_monthly import MONTH, PayrollFixture, lines, monthly
import prepare_annual_paye as annual


class AnnualControls(PayrollFixture):
    def prepare(self, rows):
        slips = monthly.read_payslips(
            self.export(rows), "Demo", MONTH, rules=annual.REGULAR + annual.TERMINATION,
            annual=True,
        )
        return annual.prepare_annual(slips)

    def test_calendar_scope_reversals_and_termination(self):
        schedules = self.prepare(
            lines() + lines("S2", end="2026-01-31") + lines("S3", factor=-1)
            + lines("S4", end="2025-12-31") + lines("S5", state="draft")
            + lines("S6", company="Other")
            + lines("S7", state="paid", amounts={"TZ_TERM_BASIC": 500000,
                                                 "TZ_TERM_LEAVE": 100000, "TZ_TERM_PAYE": -50000})
        )
        self.assertFalse(schedules[-1])
        annual.write_report(self.output, "Demo", 2026, schedules)
        book = load_workbook(self.output)
        self.addCleanup(book.close)
        cover = dict(book["Control"].values)
        self.assertEqual(cover["Confirmed payslips"], 4)
        self.assertEqual(cover["Observed PAYE"], 153000)
        self.assertEqual(book["Employee Totals"]["D2"].value, 600000)
        self.assertEqual(book["Employee Totals"]["G3"].value, 153000)
        self.assertEqual([cell.value for cell in book["Monthly Control"]["F"][1:]],
                         [103000, 50000, 153000])
        self.assertEqual(sum(cell.value for cell in book["Payslip Detail"]["I"][1:]), 153000)

    def test_missing_tax_evidence(self):
        for code, reason in [("TZ_GROSS", "TZ_PAYE"), ("TZ_TERM_BASIC", "TZ_TERM_PAYE"),
                             ("OTHER", "No regular")]:
            with self.subTest(code=code):
                _, _, detail, issues = self.prepare(lines(amounts={code: 500000}))
                self.assertIn(reason, str(issues))
                self.assertEqual(detail[0][6:8], [None, None])
