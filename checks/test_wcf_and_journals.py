"""Independent payroll journal, population, and WCF regression cases."""
import ast
import importlib.util
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from xml.etree import ElementTree

from openpyxl import load_workbook

from test_monthly import MONTH, PayrollFixture, lines, monthly
from payroll_controls import DEDUCTIONS, EMPLOYER, SALARY, expected_postings

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "reporting" / "examples"
ADDON = ROOT / "l10n_tz_hr_payroll"


def make_contract(rate=0.5, housing=75000, transport=25000):
    """Use the real contract calculation with only the ORM declarations stubbed."""
    spec = importlib.util.spec_from_file_location("tz_contract", ADDON / "models/hr_contract.py")
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"odoo": SimpleNamespace(
            fields=MagicMock(), models=SimpleNamespace(Model=SimpleNamespace))}):
        spec.loader.exec_module(module)
    return module.HrContract(tz_wcf_rate=rate, tz_housing_allowance=housing,
                             tz_transport_allowance=transport, ensure_one=lambda: None)


class ContributionTests(PayrollFixture):
    def schedules(self, rows):
        return monthly.build_schedules(monthly.read_payslips(self.export(rows), "Demo", MONTH))

    def test_rounding_ties_and_invalid_rates(self):
        contract = make_contract(housing=0, transport=0)
        for base, target in [(999999, 5000), (-999999, -5000), (1000001, 5000.01)]:
            amount = contract._tz_wcf_amount(base)
            self.assertEqual(amount, target)
            rows = lines(amounts={"TZ_BASIC": base, "TZ_GROSS": base, "TZ_WCF": amount})
            self.assertEqual(self.schedules(rows)[3][0][-1], 0)
        with self.assertRaisesRegex(ValueError, "WCF percentage"):
            make_contract(rate=-0.5)._tz_wcf_amount(1000000)

    def test_basis_and_invalid_rate(self):
        contract = make_contract()
        self.assertEqual(contract._tz_wcf_amount(1000000), 5500)
        self.assertEqual(contract._tz_wcf_amount(1000000, final_pay=True), 5000)
        self.assertEqual(make_contract(housing=0, transport=0)._tz_wcf_amount(1000000), 5000)
        with self.assertRaises(ValueError):
            make_contract(rate=101)._tz_wcf_amount(1000000)

    def test_missing_wcf_is_not_zero(self):
        data = self.schedules(lines() + [r for r in lines("S2") if r[-2] != "TZ_WCF"])
        self.assertIn("Missing employer WCF", str(data[-1]))
        monthly.write_report(self.output, "Demo", MONTH, data)
        book = load_workbook(self.output)
        self.addCleanup(book.close)
        self.assertIsNone(book["WCF"]["F2"].value)
        self.assertIsNone(book["WCF"]["F3"].value)
        self.assertIsNone(dict(book["Control"].values)["Employer WCF"])
        self.assertEqual(dict(book["Control"].values)["Review status"], "REVIEW")

    def test_offsetting_errors_do_not_clear(self):
        rows = lines() + lines("S2", factor=-1)
        for row in rows:
            if row[-2] == "TZ_WCF":
                row[-1] = 0
        data = self.schedules(rows)
        self.assertEqual(data[3][0][-1], 0)
        self.assertEqual(len(data[-1]), 2)

    def test_signed_reversals(self):
        data = self.schedules(lines() + lines("S2", factor=-1))
        self.assertFalse(data[-1])
        self.assertEqual(data[3][0][3:], [0, 0, 0, 0])
        self.assertEqual(data[4][1][-2], -5000)

    def test_termination_is_visible_and_flagged(self):
        data = self.schedules(lines(amounts={"TZ_TERM_BASIC": 500000, "TZ_TERM_SEV": 900000,
                                             "TZ_TERM_WCF": 2500}))
        self.assertEqual(data[3][0][3:], [500000, 2500, 2500, 0])
        self.assertIn("final basic pay", str(data[-1]))

    def test_unmapped_rules_and_mixed_structures_stop(self):
        with self.assertRaisesRegex(ValueError, "unmapped"):
            self.schedules(lines(amounts={"CUSTOM": 50}))
        with self.assertRaisesRegex(ValueError, "mixed"):
            self.schedules(lines() + lines(amounts={"TZ_TERM_BASIC": 200}))

    def test_salary_rule_amounts_and_account_refs(self):
        # Exercise only the packaged WCF snippets against mock fields, outside Odoo.
        tree = ElementTree.parse(ADDON / "data/hr.salary.rule.xml")
        rules = {node.findtext("field[@name='code']"): node for node in tree.findall(".//record")}
        self.assertEqual(set(rules), set(monthly.RULES))
        for code, (debit, credit) in {**EMPLOYER, **{r: (a, SALARY) for r, a in DEDUCTIONS.items()}}.items():
            for name, account in (("account_debit", debit), ("account_credit", credit)):
                field = rules[code].find(f"field[@name='{name}']")
                self.assertEqual(field.get("ref"), "l10n_tz.account_account_" + account[:-2])
        for code, target in (("TZ_WCF", 4500), ("TZ_TERM_WCF", 4000)):
            rule = rules[code]
            self.assertEqual(rule.findtext("field[@name='condition_select']"), "none")
            self.assertEqual(rule.findtext("field[@name='appears_on_payslip']"), "never")
            for rate in (0.5, 0.0):
                env = {"contract": make_contract(rate),
                       "categories": {"TZ_BASIC": 800000, "TZ_GROSS": 1000000}}
                exec(rule.findtext("field[@name='amount_python_compute']"),
                     {"__builtins__": {"round": round}}, env)
                self.assertEqual(env["result"], target)
        manifest = ast.literal_eval((ADDON / "__manifest__.py").read_text())
        files = manifest["data"]
        self.assertLess(files.index("views/hr_loan_views.xml"), files.index("views/hr_contract_views.xml"))
        ElementTree.parse(ADDON / "views/hr_contract_views.xml")


class JournalTests(PayrollFixture):
    def setUp(self):
        super().setUp()
        self.journal = self.source.with_name("journal.csv")
        self.original = (EXAMPLES / "journal.csv").read_text()
        self.journal.write_text(self.original)
        self.slips = monthly.read_payslips(EXAMPLES / "payslips.csv", "Demo", MONTH)

    def check(self, roster=EXAMPLES / "roster.csv"):
        return monthly.build_schedules(self.slips, journal=self.journal, company="Demo",
                                       month=MONTH, net_account="DEMO_NET", roster=roster)

    def test_cli_reconciles_all_sheets(self):
        run = subprocess.run([sys.executable, str(ROOT / "reporting/prepare_monthly_statutory.py"),
                              str(EXAMPLES / "payslips.csv"), str(self.output), "--company", "Demo",
                              "--month", "2026-12", "--journal", str(self.journal),
                              "--net-account", "DEMO_NET", "--roster", str(EXAMPLES / "roster.csv"),
                              "--fail-on-review"], capture_output=True, text=True, timeout=15)
        self.assertEqual(run.returncode, 0, run.stderr)
        book = load_workbook(self.output)
        self.addCleanup(book.close)
        control = dict(book["Control"].values)
        self.assertEqual(control["Review status"], "Matched supplied exports")
        self.assertEqual(control["Employer WCF"], 4500)
        self.assertEqual(control["WCF eligible pay"], 900000)
        self.assertEqual(list(book["Journal Comparison"].values)[-1][1:],
                         (1139500, 1139500, 1139500, 1139500, 0, 0))
        self.assertEqual(book["Move Control"]["D2"].value, 0)

    def test_balanced_misclassification_is_detected(self):
        self.journal.write_text(self.original.replace("21230001", "21240001"))
        data = self.check()
        self.assertEqual(data[-2][1][0][-1], 0)
        self.assertIn("21230001", str(data[-1]))
        self.assertIn("21240001", str(data[-1]))

    def test_unbalanced_moves_cannot_offset(self):
        self.journal.write_text(self.original.replace("PAY01,L1", "PAY02,L1"))
        self.assertEqual(str(self.check()[-1]).count("Unbalanced payroll move"), 2)

    def test_invalid_journal_input(self):
        for value, error in [("L1", "duplicate"), ("USD", "expected TZS"), ("NaN", "positive"),
                             ("both", "positive"), ("draft", "No posted")]:
            before, after = {"L1": ("L2", "L1"), "USD": ("TZS", "USD"),
                             "NaN": ("1000000,0", "NaN,0"), "both": ("1000000,0", "1000000,1"),
                             "draft": ("posted", "draft")}[value]
            self.journal.write_text(self.original.replace(before, after))
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, error):
                self.check()

    def test_roster_and_net_mismatches(self):
        roster = self.source.with_name("staff.csv")
        roster.write_text("Company,Month,Employee ID\nDemo,2026-12,E2\n")
        self.slips["S1"][1]["TZ_NET"] += 1
        issues = str(self.check(roster)[-1])
        for message in ("Net pay differs", "DEMO_NET", "missing from payroll", "missing from roster"):
            self.assertIn(message, issues)

    def test_reversal_and_optional_deductions(self):
        regular = lines() + lines(amounts={"TZ_HESLB": -50000, "TZ_LOAN_DED": -10000})
        for row in regular:
            if row[-2] == "TZ_NET":
                row[-1] -= 60000
        reversal = [r[:4] + ["S2"] + r[5:-1] + [-r[-1]] for r in regular]
        slips = monthly.read_payslips(self.export(regular + reversal), "Demo", MONTH)
        issues = []
        values = expected_postings(slips, "DEMO_NET", issues)
        self.assertFalse(issues)
        self.assertEqual(values["DEMO_NET"], [737000, 737000])
        self.assertEqual(values["21250001"], [50000, 50000])
        self.assertEqual(values["11020001"], [10000, 10000])
        self.assertEqual(values["21230001"], [5000, 5000])
