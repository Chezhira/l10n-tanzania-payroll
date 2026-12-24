"""Independent Tanzania payroll checks. No database or journal write access."""
import csv
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

ZERO = Decimal("0")
WCF_RATE = Decimal("0.005")
TERM = ("TZ_TERM_BASIC", "TZ_TERM_NOTICE", "TZ_TERM_LEAVE", "TZ_TERM_SEV")
DEDUCTIONS = {
    "TZ_PAYE": "21210001", "TZ_TERM_PAYE": "21210001", "TZ_NSSF_EE": "21220001",
    "TZ_HESLB": "21250001", "TZ_LOAN_DED": "11020001",
}
EMPLOYER = {
    "TZ_NSSF_ER": ("52030001", "21220001"), "TZ_SDL": ("52050001", "21240001"),
    "TZ_WCF": ("52040001", "21230001"), "TZ_TERM_WCF": ("52040001", "21230001"),
}
SALARY = "52010001"
JOURNAL_FIELDS = ("Company", "Currency", "Date", "State", "Move", "Line ID",
                  "Account", "Debit", "Credit")


def wcf_schedule(slips, issues):
    """Recalculate per slip before aggregating. Missing evidence stays blank."""
    employees = {}
    detail = []
    for ref, ((key, name, _, end), amounts) in sorted(slips.items()):
        employee = name or key
        term = any(code.startswith("TZ_TERM_") for code in amounts)
        if term and any(not code.startswith("TZ_TERM_") for code in amounts):
            raise ValueError(f"{ref}: mixed regular and termination lines")
        basic = amounts.get("TZ_TERM_BASIC" if term else "TZ_BASIC")
        fixed = ZERO if term else amounts.get("TZ_HA", ZERO) + amounts.get("TZ_TA", ZERO)
        base = basic + fixed if basic is not None else None
        recorded = amounts.get("TZ_TERM_WCF" if term else "TZ_WCF")
        expected = variance = None
        if end < date(2022, 7, 1):
            issues.append([ref, key, "Review historical WCF tariff before July 2022"])
        elif base is None:
            issues.append([ref, key, "Missing basic pay for WCF calculation"])
        else:
            expected = (base * WCF_RATE).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if recorded is None:
            issues.append([ref, key, "Missing employer WCF rule"])
        elif expected is not None:
            variance = recorded - expected
            if variance:
                issues.append([ref, key, "WCF differs from 0.5% of eligible pay"])
        if term:
            issues.append([ref, key, "Confirm final basic pay and any recurring allowances against regular payroll"])
        elif base is not None and amounts.get("TZ_GROSS") != base + amounts.get("TZ_OA", ZERO):
            issues.append([ref, key, "Gross does not tie to basic, fixed allowances and other earnings"])
        values = [base, expected, recorded, variance]
        detail.append([ref, key, employee, basic, fixed, *values])
        row = employees.setdefault(key, [key, employee, 0, ZERO, ZERO, ZERO, ZERO])
        row[2] += 1
        for i, amount in enumerate(values, 3):
            row[i] = None if amount is None or row[i] is None else row[i] + amount
    return [employees[k] for k in sorted(employees)], detail


def read_csv(path, fields):
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        headers = reader.fieldnames or []
        if len(headers) != len(set(headers)) or not set(fields) <= set(headers):
            raise ValueError("Expected unique headers including " + ", ".join(fields))
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"Malformed row at line {reader.line_num}")
            yield {field: row[field].strip() for field in fields}


def check_roster(path, company, month, slips, issues):
    roster = set()
    for row in read_csv(path, ("Company", "Month", "Employee ID")):
        if row["Company"] != company or row["Month"] != month.strftime("%Y-%m"):
            continue
        key = row["Employee ID"]
        if not key or key in roster:
            raise ValueError("Missing or duplicate roster ID")
        roster.add(key)
    if not roster:
        raise ValueError("No employees in the selected roster period")
    observed = {identity[0] for identity, _ in slips.values()}
    for key in sorted(roster - observed):
        issues.append(["", key, "Roster employee missing from payroll"])
    for key in sorted(observed - roster):
        issues.append(["", key, "Payroll employee missing from roster"])
    return len(roster)


def totals():
    return defaultdict(lambda: [ZERO, ZERO])


def expected_postings(slips, net_account, issues):
    """Reconstruct both sides, keeping reversal turnover visible."""
    accounts = {SALARY, *DEDUCTIONS.values(), *(a for pair in EMPLOYER.values() for a in pair)}
    if not net_account or net_account in accounts:
        raise ValueError("Supply a distinct company net salary payable account")
    expected = totals()

    def add(account, balance):
        expected[account][int(balance < 0)] += abs(balance)

    for ref, ((employee, _, _, _), amounts) in sorted(slips.items()):
        term = any(code.startswith("TZ_TERM_") for code in amounts)
        net_rule = "TZ_TERM_NET" if term else "TZ_NET"
        tax_rule = "TZ_TERM_PAYE" if term else "TZ_PAYE"
        gross = (sum(amounts.get(k, ZERO) for k in TERM) if term
                 else amounts.get("TZ_GROSS", ZERO))
        deductions = sum(amounts.get(k, ZERO) for k in DEDUCTIONS)
        if net_rule not in amounts or tax_rule not in amounts:
            issues.append([ref, employee, f"Require {net_rule} and {tax_rule} to verify posting"])
        net = amounts.get(net_rule, ZERO)
        if gross + deductions != net:
            issues.append([ref, employee, "Net pay differs from earnings plus signed deductions"])
        for rule, account in DEDUCTIONS.items():
            amount = amounts.get(rule, ZERO)
            if amount * gross > 0:
                issues.append([ref, employee, f"Review sign of {rule}"])
            add(account, amount)
        add(SALARY, gross)
        add(net_account, -net)
        for rule, (expense, liability) in EMPLOYER.items():
            amount = amounts.get(rule, ZERO)
            if amount * gross < 0:
                issues.append([ref, employee, f"Review sign of {rule}"])
            add(expense, amount)
            add(liability, -amount)
    return expected


def reconcile(path, company, month, slips, net_account, issues):
    expected = expected_postings(slips, net_account, issues)
    posted, moves = totals(), totals()
    seen, detail = set(), []
    for row in read_csv(path, JOURNAL_FIELDS):
        if row["Company"] != company:
            continue
        day = date.fromisoformat(row["Date"])
        if (day.year, day.month) != (month.year, month.month):
            continue
        move, line, account = row["Move"], row["Line ID"], row["Account"]
        if not move or not line or not account or line in seen:
            raise ValueError("Missing journal identifier/account or duplicate line ID")
        seen.add(line)
        if row["Currency"] != "TZS":
            raise ValueError(f"{line}: expected TZS ledger amounts")
        if row["State"].lower() != "posted":
            issues.append([move, "", f"Line {line} is not posted and was excluded"])
            continue
        try:
            debit, credit = (Decimal(row[k] or "0") for k in ("Debit", "Credit"))
        except InvalidOperation as exc:
            raise ValueError(f"{line}: invalid journal amount") from exc
        if (not debit.is_finite() or not credit.is_finite() or min(debit, credit) < 0
                or bool(debit) == bool(credit)):
            raise ValueError(f"{line}: require one positive debit or credit")
        for pair in (posted[account], moves[move]):
            pair[0] += debit
            pair[1] += credit
        detail.append([move, line, day.isoformat(), account, debit, credit])
    if not detail:
        raise ValueError("No posted journal lines in the selected company and month")
    move_rows, comparison = [], []
    for move, (debit, credit) in sorted(moves.items()):
        move_rows.append([move, debit, credit, debit - credit])
        if debit != credit:
            issues.append([move, "", "Unbalanced payroll move"])
    for account in sorted(expected.keys() | posted.keys()):
        debit, credit = expected[account]
        actual_dr, actual_cr = posted[account]
        comparison.append([account, debit, credit, actual_dr, actual_cr,
                           actual_dr - debit, actual_cr - credit])
        if debit != actual_dr or credit != actual_cr:
            issues.append(["", "", f"Account {account} differs from payroll"])
    return comparison, move_rows, detail
