# Monthly payroll controls

Prepare WCF, NSSF and SDL schedules from confirmed Odoo payslip lines. Compare the employee population against an independent roster and the accounting movements against posted journal lines. The tool reads local CSV files and creates a new Excel workbook. It never calls Odoo, posts entries or files a return.

## Run the fictional example

From the repository root in a virtual environment, run the following commands.

```sh
python -m pip install XlsxWriter
python reporting/prepare_monthly_statutory.py reporting/examples/payslips.csv payroll-review.xlsx \
  --company Demo --month 2026-12 --roster reporting/examples/roster.csv \
  --journal reporting/examples/journal.csv --net-account DEMO_NET --fail-on-review
```

The sample gives TZS 1,000,000 gross, including a TZS 100,000 bonus. The eligible base is TZS 900,000 and employer WCF is TZS 4,500. Net pay remains TZS 797,000. The posted debits and credits each total TZS 1,139,500. The fictional account DEMO_NET must be replaced with the actual net salary payable account for a company check.

## Prepare the source files

Use the exact column names in the [three sample files](examples/). Preserve account codes and employee IDs as text. Use ISO dates and unformatted decimal values in TZS. Keep live exports and reports outside the repository.

1. **Payslips** — Supply one row per calculation rule including hidden employer contributions. Select by company and payslip end month. Only `done` and `paid` states are in scope. Retain zero rules when applicable and use signed reversals. Export unique payslip references. A deduction is negative on an ordinary payslip. The detail sheet keeps source signs while the NSSF summary presents the employee contribution as positive. Unmapped monthly rules, duplicate rules and inconsistent identities stop processing.
2. **Roster** — Obtain a separate list of employees due to be covered, including joiners and leavers. Provide a unique employee ID for each company and month. Check both missing and unexpected employees. Without this file, coverage is limited to the payroll export.
3. **Journal** — Supply all lines of the relevant payroll accrual moves, including reversals. Exclude bank settlements, opening balances, unrelated moves and remittances. Use a unique journal-item ID per line and a unique move reference per entry. The checker filters by company and accounting month, flags unposted rows and compares posted debit and credit turnover separately by account. Use positive amounts on one side only. Differences use the posted amount less the expected amount. Cross-month postings, custom charts and netted reversals may require separate reconciliation.

Both roster and journal checks are optional for a schedules-only run. Always pair `--journal` with `--net-account`. With `--fail-on-review`, an incomplete check or exception exits with code 2 after saving the workbook. Invalid inputs exit with code 1. Use a fresh output filename for every run.

## Review the controls

- **WCF** and **WCF Detail** compare each recorded employer contribution with 0.5% of basic plus fixed housing and transport, rounded half up to two decimals per slip. This checks the [Mainland WCF guidance](https://www.wcf.go.tz/announcements/contribution-rate-is-5-for-government-and-private-sector) and [July 2022 tariff amendment](https://www.wcf.go.tz/uploads/documents/en-1666602227-sw1658489842-GN%20No.%20478F%20Tariff%20Regulation.pdf). Earlier periods require separate review. Confirm the classification of any additional recurring pay. Contract overrides and rounding differences can trigger exceptions. Missing WCF evidence leaves the affected totals blank.
- **NSSF**, **SDL** and the gross control summarize regular pay only. Final pay uses `TZ_TERM_WCF` on final basic and is always flagged to check allowances and possible duplicate basic pay. Separate regular and termination slips are required.
- **Journal Comparison** reconstructs expected cost, deductions, net salary and employer contributions from recorded rules. **Move Control** checks each journal for balance. **Posted Lines** preserves the selected entries. Use the [account mapping](../README.md#accounting-integration) to investigate each difference. Matching monthly account totals cannot prove individual employee allocations or confirm payment.
- **Control** shows the scope and status. **Exceptions** lists discrepancies even if they offset in aggregate. A match covers only the supplied exports. Review the source totals, classification and statutory rates before sign-off. These are test-ready workpapers. Live Enterprise export and posting checks remain open.

## Annual PAYE reconciliation

Use the same normalized payslip export and keep the original deduction signs.
Include `TZ_GROSS` and `TZ_PAYE` for regular payroll and the available
`TZ_TERM_BASIC`, `TZ_TERM_NOTICE`, `TZ_TERM_LEAVE`, `TZ_TERM_SEV`, and
`TZ_TERM_PAYE` lines for termination payroll.

```sh
python reporting/prepare_annual_paye.py payslip-lines.csv annual-paye.xlsx \
  --company "Demo Company" --year 2026
```

The calendar year is determined by payslip period end. The workbook reports
regular and termination amounts separately, reconciles employee and month
totals to the included payslips, and flags missing calculation lines. Earnings
columns reflect amounts recorded in payroll and should be reviewed separately
from taxable income. Observed PAYE totals can be incomplete while exceptions
remain open. Compare them with the PAYE liability ledger, adjustments and
remittance evidence. This working paper does not reproduce a TRA filing form.
