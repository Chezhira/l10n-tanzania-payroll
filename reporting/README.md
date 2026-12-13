# Monthly NSSF and SDL review schedules

This standalone Python tool turns a normalized Odoo payslip-line export into
an Excel workbook with employee-level **NSSF** and **SDL** schedules,
**Payslip Detail**, **Exceptions** and monthly **Control** totals.

Export one row per payslip calculation line with these exact headers:

```csv
Company,Currency,Period End,State,Payslip,Employee ID,Employee,NSSF Number,Rule Code,Total
Demo Company,TZS,2026-06-30,done,DEMO-001,E001,Demo Employee,NSSF-DEMO,TZ_GROSS,1000000
Demo Company,TZS,2026-06-30,done,DEMO-001,E001,Demo Employee,NSSF-DEMO,TZ_NSSF_EE,-100000
Demo Company,TZS,2026-06-30,done,DEMO-001,E001,Demo Employee,NSSF-DEMO,TZ_NSSF_ER,100000
Demo Company,TZS,2026-06-30,done,DEMO-001,E001,Demo Employee,NSSF-DEMO,TZ_SDL,35000
```

Select the company and month. The tool includes `done` and `paid` payslips by
period end and uses the rule totals recorded on each payslip. Export the source
totals with their original signs, including signed reversals. For the employee
NSSF rule, the tool reverses the deduction sign for presentation. A missing
rule is flagged and its amount remains blank in Payslip Detail. Resolve
exceptions before using employee or control totals.

```sh
python -m pip install XlsxWriter
python reporting/prepare_monthly_statutory.py payslip-lines.csv monthly-schedules.xlsx \
  --company "Demo Company" --month 2026-06
```

Check these schedules against the payroll register and the NSSF and SDL
liability accounts, including any manual adjustments. Payroll Gross is the
gross rule output. Verify the applicable statutory base, employer eligibility
and any exceptions separately. These are review workpapers. The live filing
templates and an Enterprise payslip export remain to be validated.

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
