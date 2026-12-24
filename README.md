# l10n_tz_hr_payroll — Tanzania Payroll Localization for Odoo 18

[![License: LGPL-3](https://img.shields.io/badge/License-LGPL_3-blue.svg)](https://www.gnu.org/licenses/lgpl-3.0)
[![Odoo 18](https://img.shields.io/badge/Odoo-18.0-purple.svg)](https://www.odoo.com)

**Author:** Zahidah Murira
**GitHub:** https://github.com/Chezhira
**Companion module:** [l10n_tz](https://github.com/Chezhira/l10n-tanzania) — Tanzania Accounting Localization (required)

---

## Overview

The payroll module targets Odoo 18. The [NSSF, SDL and PAYE review workbooks](reporting/README.md) are **ready for testing**. They run separately from Odoo against an exported CSV. They do not post journals or submit returns.

### Financial verification

[GitHub Actions](https://github.com/Chezhira/l10n-tanzania-payroll/actions/workflows/financial-controls.yml) tests synthetic payslip lines on pull requests and updates to main. To repeat the checks from the repository root, run the following commands in a virtual environment.

```sh
python -m pip install XlsxWriter==3.2.5 openpyxl==3.1.5
python -m unittest discover -v -s checks
```

Before using a workbook for a close, retain the following evidence privately.

1. Export finalized payslip lines from a test company. Record the company, period, currency, slip count and gross total. Verify that draft slips and other companies are excluded.
2. Compare employee and employer contributions and SDL to the source payroll register. Reconcile monthly and annual PAYE to individual slips, including terminations and reversals. Investigate missing rules, duplicated lines and conflicting membership details.
3. Tie each liability to the posted journal and explain differences to remittance records. Record the reviewer, tested revision and unresolved amounts. A separate monthly WCF schedule and statutory filing templates are still outstanding.

Never commit staff data, exports or generated payroll workbooks.

---

## Statutory Coverage

### PAYE — Pay As You Earn (Income Tax Act 2004 as amended)

| Monthly Gross (TZS) | Rate | Cumulative Tax at Band Top |
|---------------------|------|---------------------------|
| 0 — 270,000 | 0% | 0 |
| 270,001 — 520,000 | 8% | 20,000 |
| 520,001 — 760,000 | 20% | 68,000 |
| 760,001 — 1,000,000 | 25% | 128,000 |
| Above 1,000,000 | 30% | — |

Formula matches TRA standard Excel computation. **Verify bands annually against Finance Act amendments.**
Remittance: **7th of the following month** via TRA online portal.

---

### NSSF — National Social Security Fund (NSSF Act Cap 50 R.E 2018)

| Contribution | Rate | Paid By |
|-------------|------|---------|
| Employee | 10% of gross | Deducted from employee |
| Employer | 10% of gross | Employer cost |
| **Total remitted** | **20% of gross** | Combined |

Remittance: **30th of the following month.**

---

### SDL — Skills and Development Levy (VET Act s.14)

- Rate: **3.5% of gross payroll**
- Employer only — not deducted from employee
- Applies to employers with **10+ employees**
- Remittance: **7th of the following month** with SDL return

---

### WCF — Workers Compensation Fund (WCF Act Cap 263)

- Rate configured **per employee contract** (industry-specific)
- Default: **0.5%** (clerical/office)
- Manufacturing: ~1.0% | Construction/Mining: ~2.0%
- Employer only

---

### HESLB — Higher Education Students Loans Board

- Applies only where employee has an active loan
- Fixed monthly amount set on the employee contract
- Toggle: **HESLB Loan Active** checkbox on contract

---

## Loans & Salary Advances

Built-in `hr.loan` model handles both:

| Type | Recovery Method |
|------|----------------|
| **Staff Loan** | Fixed monthly instalment until balance cleared |
| **Salary Advance** | Full amount recovered in next payroll run |

Workflow: **Draft → Approved → Active → Closed** (auto-closes when balance = 0)

Recovery lines created automatically on payslip confirmation. Full history visible per loan record.

---

## Leave Without Pay (LWOP)

Handled automatically — no extra configuration needed. When an employee has unpaid leave approved in Odoo's Leave module, the basic salary prorates accordingly:

```
Basic = Contract Wage × (Worked Days / Total Days)
```

**Overtime** is handled via native Odoo Work Entry Types — configure the multiplier (e.g. 1.5×) on the work entry type and it feeds into payslip automatically.

---

## Salary Rules

| Code | Name | Type | Appears on Payslip |
|------|------|------|--------------------|
| TZ_BASIC | Basic Salary (prorated) | Earning | ✅ |
| TZ_HA | Housing Allowance | Earning | ✅ |
| TZ_TA | Transport Allowance | Earning | ✅ |
| TZ_OA | Other Allowances / Bonus | Earning | ✅ |
| TZ_GROSS | Gross Salary | Gross | ✅ |
| TZ_PAYE | PAYE (Income Tax) | Deduction | ✅ |
| TZ_NSSF_EE | NSSF Employee 10% | Deduction | ✅ |
| TZ_HESLB | HESLB Loan Repayment | Deduction | ✅ |
| TZ_LOAN_DED | Loan / Advance Recovery | Deduction | ✅ |
| TZ_NSSF_ER | NSSF Employer 10% | Employer Cost | ❌ |
| TZ_SDL | SDL Employer 3.5% | Employer Cost | ❌ |
| TZ_WCF | WCF Levy | Employer Cost | ❌ |
| TZ_NET | Net Pay | Net | ✅ |

Termination structure: TZ_TERM_BASIC, TZ_TERM_NOTICE, TZ_TERM_LEAVE, TZ_TERM_SEV, TZ_TERM_PAYE, TZ_TERM_NET.

---

## Accounting Integration

All rules post automatically to `l10n_tz` accounts:

| Rule | Debit | Credit |
|------|-------|--------|
| TZ_PAYE | 21210001 PAYE Payable | 52010001 Salaries |
| TZ_NSSF_EE | 21220001 NSSF Payable | 52010001 Salaries |
| TZ_HESLB | 21250001 HESLB Payable | 52010001 Salaries |
| TZ_LOAN_DED | 11020001 Staff Loans | 52010001 Salaries |
| TZ_NSSF_ER | 52030001 NSSF Employer Exp | 21220001 NSSF Payable |
| TZ_SDL | 52050001 SDL Expense | 21240001 SDL Payable |
| TZ_WCF | 52040001 WCF Levy | 21230001 WCF Payable |

---

## Installation

### Prerequisite
Install `l10n_tz` first: https://github.com/Chezhira/l10n-tanzania

### Steps
1. Copy `l10n_tz_hr_payroll` folder into your Odoo addons path
2. Restart Odoo server
3. Update module list: Settings → Technical → Update Module List
4. Install: search **"Tanzania Payroll"** in Apps

---

## Contract Configuration

For each employee contract, set on the **Tanzania Statutory** tab:

- **WCF Rate (%)** — industry rate (default 0.5%)
- **Housing Allowance** — monthly TZS amount if applicable
- **Transport Allowance** — monthly TZS amount if applicable
- **HESLB Loan Active** — tick + enter monthly deduction amount

For loans and advances: Payroll → Loans & Advances → New

---

## Monthly NSSF and SDL and annual PAYE schedules

See the [payroll reporting tools](reporting/README.md) for monthly and annual Excel schedules built from confirmed payslip lines.

## Monthly Remittance Checklist

After each payroll run:
- [ ] PAYE + SDL return filed and paid to TRA by **7th**
- [ ] NSSF (20% combined) paid to NSSF by **30th**
- [ ] WCF levy remitted per WCF schedule
- [ ] HESLB deductions remitted monthly
- [ ] Payslips issued to all employees

---

## Version compatibility

The payroll manifest on `main` targets Odoo 18.0.1.0.0. Live journal posting, Enterprise export compatibility and other Odoo versions still require verification.

---

## Roadmap

| Feature | Status |
|---------|--------|
| PAYE + LWOP + Loans/Advances | ✅ Complete |
| Annual PAYE reconciliation | Excel working paper ready for testing |
| NSSF monthly schedule report | Excel working paper ready for testing |
| SDL monthly return report | Excel working paper ready for testing |
| Payslip PDF (TRA format) | 📋 Planned |
| Odoo 20 support | Unverified |

---

## Contributing

Pull requests welcome. Ensure any rate changes reference the relevant TRA publication or Finance Act amendment.

---

## Legal Disclaimer

Statutory rates change with each Finance Act. Always verify current rates with TRA, NSSF, WCF, and HESLB before processing payroll. This module is a starting point — the maintainer accepts no liability for errors arising from outdated rates.

---

## License

LGPL-3.0
