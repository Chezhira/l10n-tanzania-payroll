"""Prepare a Tanzania annual PAYE reconciliation from confirmed payslip lines."""

import argparse
import csv
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

from xlsxwriter import Workbook

from prepare_monthly_statutory import read_payslips


TERMINATION_EARNINGS = ("TZ_TERM_BASIC", "TZ_TERM_NOTICE", "TZ_TERM_LEAVE", "TZ_TERM_SEV")
REGULAR = ("TZ_GROSS", "TZ_PAYE")
TERMINATION = (*TERMINATION_EARNINGS, "TZ_TERM_PAYE")
AMOUNTS = ("Regular Gross", "Termination Earnings", "Regular PAYE", "Termination PAYE", "Total PAYE")


def prepare_annual(slips):
    employees, months = {}, defaultdict(lambda: [Decimal(0)] * len(AMOUNTS))
    details, exceptions = [], []
    for reference, ((employee_id, name, _, end), rules) in sorted(slips.items()):
        display_name = name or employee_id
        employee_name, employee_totals = employees.setdefault(
            employee_id, (display_name, [Decimal(0)] * len(AMOUNTS))
        )
        if employee_name != display_name:
            exceptions.append([reference, employee_id, "Employee name differs across payslips"])
        has_regular = any(code in rules for code in REGULAR)
        has_termination = any(code in rules for code in TERMINATION)
        if not has_regular and not has_termination:
            exceptions.append([reference, employee_id, "No regular or termination PAYE rules"])
        missing = []
        if has_regular:
            missing.extend(code for code in REGULAR if code not in rules)
        if has_termination:
            missing.extend(code for code in ("TZ_TERM_BASIC", "TZ_TERM_PAYE") if code not in rules)
        if missing:
            exceptions.append([reference, employee_id, "Missing rules: " + ", ".join(missing)])

        ordinary_tax = rules.get("TZ_PAYE")
        termination_tax = rules.get("TZ_TERM_PAYE")
        regular_paye = -ordinary_tax if ordinary_tax is not None else None
        termination_paye = -termination_tax if termination_tax is not None else None
        paye_total = sum(value for value in (regular_paye, termination_paye) if value is not None)
        termination_values = [rules[code] for code in TERMINATION_EARNINGS if code in rules]
        termination_earnings = sum(termination_values) if termination_values else None
        amounts = [rules.get("TZ_GROSS"), termination_earnings, regular_paye, termination_paye, paye_total]
        details.append([reference, end.isoformat(), employee_id, display_name, *amounts])
        month_totals = months[end.isoformat()[:7]]
        for index, amount in enumerate(amounts):
            if amount is not None:
                employee_totals[index] += amount
                month_totals[index] += amount
    annual = [[employee_id, name, *totals] for employee_id, (name, totals) in sorted(employees.items())]
    monthly = [[month, *totals] for month, totals in sorted(months.items())]
    return annual, monthly, details, exceptions


def write_report(path, company, year, schedules):
    annual, monthly, details, exceptions = schedules
    with path.open("xb") as destination:
        with Workbook(destination, {"strings_to_formulas": False, "strings_to_urls": False}) as book:
            heading = book.add_format({"bold": True, "bg_color": "#E3EBF4"})
            money = book.add_format({"num_format": "#,##0.00;(#,##0.00)"})
            totals_format = book.add_format({"bold": True, "top": 1, "num_format": "#,##0.00;(#,##0.00)"})
            control = book.add_worksheet("Control")
            for index, row in enumerate((
                ("Company", company), ("Calendar year (payslip end)", year),
                ("Currency", "TZS"), ("Confirmed payslips", len(details)),
                ("Employees", len(annual)), ("Review exceptions", len(exceptions)),
                ("Observed PAYE", sum(row[-1] for row in annual)),
                ("Review status", "Resolve exceptions and reconcile PAYE to GL and remittances."),
            )):
                control.write_row(index, 0, row, money if index == 6 else None)
            control.set_column(0, 0, 34)
            control.set_column(1, 1, 82)
            for title, columns, rows, first_amount, show_total in (
                ("Employee Totals", ("Employee ID", "Employee", *AMOUNTS), annual, 2, True),
                ("Monthly Control", ("Month", *AMOUNTS), monthly, 1, True),
                ("Payslip Detail", ("Payslip", "Period End", "Employee ID", "Employee", *AMOUNTS),
                 details, 4, False),
                ("Exceptions", ("Payslip", "Employee ID", "Review Reason"), exceptions, None, False),
            ):
                sheet = book.add_worksheet(title)
                sheet.write_row(0, 0, columns, heading)
                for index, row in enumerate(rows, 1):
                    sheet.write_row(index, 0, row)
                sheet.set_column(0, len(columns) - 1, 23)
                sheet.freeze_panes(1, 0)
                sheet.autofilter(0, 0, len(rows), len(columns) - 1)
                if first_amount is not None:
                    sheet.set_column(first_amount, len(columns) - 1, 23, money)
                else:
                    sheet.set_column(2, 2, 68)
                if show_total:
                    row = len(rows) + 1
                    sheet.write(row, 0, "Total", totals_format)
                    for col in range(first_amount, len(columns)):
                        sheet.write(row, col, sum(item[col] for item in rows), totals_format)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("payslip_lines", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--company", required=True)
    parser.add_argument("--year", required=True, type=int)
    args = parser.parse_args()
    if args.output.suffix.lower() != ".xlsx":
        parser.error("output must end in .xlsx")
    try:
        slips = read_payslips(
            args.payslip_lines, args.company, date(args.year, 1, 1),
            rules=REGULAR + TERMINATION, annual=True,
        )
        schedules = prepare_annual(slips)
        write_report(args.output, args.company, args.year, schedules)
    except (ValueError, csv.Error, OSError) as error:
        parser.exit(1, f"Annual PAYE working paper failed: {error}\n")
    print(f"Prepared {len(slips)} payslips and {len(schedules[-1])} review exceptions.")


if __name__ == "__main__":
    main()
