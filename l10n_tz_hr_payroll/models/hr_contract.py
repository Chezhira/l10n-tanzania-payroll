from odoo import api, fields, models


class HrContract(models.Model):
    """Tanzania contract extensions for statutory payroll configuration."""

    _inherit = "hr.contract"

    # ── WCF ──────────────────────────────────────────────────────────
    tz_wcf_rate = fields.Float(
        string="WCF Rate (%)",
        default=0.5,
        help="Employer WCF rate in percent. Tanzania Mainland reference rate is 0.5%. "
             "Check any override against the applicable tariff. A blank or zero uses 0.5%.",
    )

    # ── HESLB ─────────────────────────────────────────────────────────
    tz_heslb_active = fields.Boolean(
        string="HESLB Loan Active",
        default=False,
        help="Tick if this employee has an active HESLB loan deduction.\n"
             "Deduction = 15% of basic salary, per HESLB Act.\n"
             "No manual amount needed — calculated automatically.",
    )

    # ── Optional Allowances ───────────────────────────────────────────
    tz_housing_allowance = fields.Float(
        string="Housing Allowance (TZS)",
        default=0.0,
        help="Monthly housing allowance. Taxable — included in gross for PAYE.",
    )
    tz_transport_allowance = fields.Float(
        string="Transport Allowance (TZS)",
        default=0.0,
        help="Monthly transport allowance. Taxable per TRA — included in gross.",
    )

    # ── Loan / Advance Summary (computed) ────────────────────────────
    tz_active_loan_ids = fields.One2many(
        "hr.loan",
        "contract_id",
        string="Active Loans & Advances",
        domain=[("state", "in", ["approved", "active"])],
    )
    tz_total_loan_balance = fields.Float(
        string="Total Loan Balance Outstanding (TZS)",
        compute="_compute_loan_balance",
        help="Sum of all outstanding loan and advance balances for this employee.",
    )
    tz_monthly_loan_deduction = fields.Float(
        string="Total Monthly Loan Deduction (TZS)",
        compute="_compute_loan_balance",
        help="Total amount that will be deducted from next payslip for loans/advances.",
    )

    def _compute_loan_balance(self):
        for contract in self:
            active_loans = self.env["hr.loan"].search([
                ("employee_id", "=", contract.employee_id.id),
                ("state", "in", ["approved", "active"]),
            ])
            contract.tz_total_loan_balance = sum(
                l.balance_outstanding for l in active_loans
            )
            # Total loan/advance deduction for next payslip
            contract.tz_monthly_loan_deduction = sum(
                l._get_instalment_for_month(fields.Date.today())
                for l in active_loans
            )
