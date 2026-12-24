"""Build monthly NSSF and SDL review schedules from confirmed Odoo payslip lines."""

import argparse
import csv
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from xlsxwriter import Workbook


FIELDS = ("Company", "Currency", "Period End", "State", "Payslip", "Employee ID",
          "Employee", "NSSF Number", "Rule Code", "Total")
RULES = ("TZ_GROSS", "TZ_NSSF_EE", "TZ_NSSF_ER", "TZ_SDL")


def read_payslips(path, company, period, *, rules=RULES, annual=False):
    slips = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        headers = reader.fieldnames or []
        if not set(FIELDS) <= set(headers) or len(headers) != len(set(headers)):
            raise ValueError("Expected unique headers including: " + ", ".join(FIELDS))
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"Line {reader.line_num}: row does not match headers")
            row = {key: row[key].strip() for key in FIELDS}
            if row["Company"] != company or row["State"].lower() not in {"done", "paid"}:
                continue
            try:
                end = date.fromisoformat(row["Period End"])
                if end.year != period.year or (not annual and end.month != period.month):
                    continue
                if row["Currency"] != "TZS":
                    raise ValueError("expected TZS payslip totals")
                slip, employee_id = row["Payslip"], row["Employee ID"]
                if not slip or not employee_id:
                    raise ValueError("payslip and employee IDs are required")
                identity = (employee_id, row["Employee"], row["NSSF Number"], end)
                existing, amounts = slips.setdefault(slip, (identity, {}))
                if existing != identity:
                    raise ValueError(f"conflicting metadata for payslip {slip}")
                rule = row["Rule Code"]
                if rule not in rules:
                    continue
                amount = Decimal(row["Total"])
                if not amount.is_finite():
                    raise ValueError("rule amount must be finite")
                if rule in amounts:
                    raise ValueError(f"duplicate {rule} for payslip {slip}")
                amounts[rule] = amount
            except (ValueError, InvalidOperation) as error:
                raise ValueError(f"Line {reader.line_num}: {error}") from error
    if not slips:
        raise ValueError("no confirmed payslips found for the selected company and period")
    return slips


def build_schedules(slips):
    employees = {}
    detail, exceptions = [], []
    for slip, ((employee_id, name, number, end), amounts) in sorted(slips.items()):
        employee = name or employee_id
        values = [amounts.get(rule) for rule in RULES]
        if values[1] is not None:
            values[1] = -values[1]  # Convert the deduction to contribution sign; preserve credit reversals.
        detail.append([slip, end.isoformat(), employee_id, employee, number, *values])
        missing = [rule for rule in RULES if rule not in amounts]
        if missing:
            exceptions.append([slip, employee_id, "Missing rules: " + ", ".join(missing)])
        if not number and any(values[1:3]):
            exceptions.append([slip, employee_id, "Missing NSSF membership number"])
        stored_name, numbers, totals = employees.setdefault(
            employee_id, (employee, set(), [Decimal(0)] * len(RULES))
        )
        if stored_name != employee:
            exceptions.append([slip, employee_id, "Employee name differs across payslips"])
        if number:
            numbers.add(number)
        for column, value in enumerate(values):
            if value is not None:
                totals[column] += value

    nssf, sdl = [], []
    for employee_id, (employee, numbers, totals) in sorted(employees.items()):
        if len(numbers) > 1:
            exceptions.append(["", employee_id, "Conflicting NSSF membership numbers"])
        number = next(iter(numbers)) if len(numbers) == 1 else ""
        gross, employee_nssf, employer_nssf, levy = totals
        nssf.append([employee_id, employee, number, gross, employee_nssf, employer_nssf,
                     employee_nssf + employer_nssf])
        sdl.append([employee_id, employee, gross, levy])
    return nssf, sdl, detail, exceptions


def write_report(path, company, month, schedules):
    nssf, sdl, detail, exceptions = schedules
    with path.open("xb") as destination:
        with Workbook(destination, {"strings_to_formulas": False, "strings_to_urls": False}) as book:
            header = book.add_format({"bold": True, "bg_color": "#E3EBF4"})
            money = book.add_format({"num_format": "#,##0.00;(#,##0.00)"})
            total = book.add_format({"bold": True, "top": 1, "num_format": "#,##0.00;(#,##0.00)"})
            cover = book.add_worksheet("Control")
            for index, row in enumerate((
                ("Company", company), ("Payroll month (payslip end)", month.strftime("%Y-%m")),
                ("Currency", "TZS"), ("Payslips", len(detail)), ("Employees", len(nssf)),
                ("Exceptions", len(exceptions)), ("Gross pay", sum(row[3] for row in nssf)),
                ("Employee NSSF", sum(row[4] for row in nssf)),
                ("Employer NSSF", sum(row[5] for row in nssf)),
                ("Total NSSF", sum(row[6] for row in nssf)),
                ("Employer SDL", sum(row[3] for row in sdl)),
                ("Review status", "Resolve exceptions and reconcile to payroll liability accounts before filing."),
            )):
                cover.write_row(index, 0, row, money if 6 <= index <= 10 else None)
            cover.set_column(0, 0, 32)
            cover.set_column(1, 1, 82)
            for name, headers, rows, first_amount in (
                ("NSSF", ["Employee ID", "Employee", "NSSF Number", "Payroll Gross",
                          "Employee NSSF", "Employer NSSF", "Total NSSF"], nssf, 3),
                ("SDL", ["Employee ID", "Employee", "Payroll Gross", "Employer SDL"], sdl, 2),
                ("Payslip Detail", ["Payslip", "Period End", "Employee ID", "Employee", "NSSF Number",
                                    *RULES], detail, 5),
                ("Exceptions", ["Payslip", "Employee ID", "Review reason"], exceptions, None),
            ):
                sheet = book.add_worksheet(name)
                sheet.write_row(0, 0, headers, header)
                for index, row in enumerate(rows, 1):
                    sheet.write_row(index, 0, row)
                sheet.set_column(0, len(headers) - 1, 22)
                sheet.freeze_panes(1, 0)
                sheet.autofilter(0, 0, len(rows), len(headers) - 1)
                if first_amount is not None:
                    sheet.set_column(first_amount, len(headers) - 1, 21, money)
                if name in {"NSSF", "SDL"}:
                    sheet.write(len(rows) + 1, 0, "Total", total)
                    for col in range(first_amount, len(headers)):
                        sheet.write(len(rows) + 1, col, sum(row[col] for row in rows), total)
                if name == "Exceptions":
                    sheet.set_column(2, 2, 68)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("payslip_lines", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--company", required=True)
    parser.add_argument("--month", required=True, help="Payroll month in YYYY-MM format")
    args = parser.parse_args()
    if args.output.suffix.lower() != ".xlsx":
        parser.error("output must end in .xlsx")
    try:
        month = date.fromisoformat(args.month + "-01")
        slips = read_payslips(args.payslip_lines, args.company, month)
        schedules = build_schedules(slips)
        write_report(args.output, args.company, month, schedules)
    except (ValueError, csv.Error, OSError) as error:
        parser.exit(1, f"Payroll schedules failed: {error}\n")
    print(f"Prepared {len(slips)} payslips and {len(schedules[-1])} review exceptions.")


if __name__ == "__main__":
    main()
