from odoo import models, fields, api
from odoo.exceptions import ValidationError


class PettyCashRequest(models.Model):
    _name = 'petty.cash.request'
    _description = 'Petty Cash Request'
    _inherit = ['portal.mixin', 'mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char('Reference', required=True, copy=False, readonly=True, default='New')
    date = fields.Date('Request Date', required=True, default=fields.Date.context_today, tracking=True)
    employee_id = fields.Many2one('hr.employee', 'Employee', required=True,
                                   default=lambda self: self.env['hr.employee'].search([('user_id', '=', self.env.uid)], limit=1),
                                   tracking=True)
    department_id = fields.Many2one('hr.department', 'Department', related='employee_id.department_id', store=True)
    line_ids = fields.One2many('petty.cash.request.line', 'request_id', 'Purpose Lines', copy=True)
    amount = fields.Monetary('Requested Amount', compute='_compute_amount', store=True, tracking=True)
    currency_id = fields.Many2one('res.currency', 'Currency', required=True,
                                   default=lambda self: self.env.company.currency_id)
    company_id = fields.Many2one('res.company', 'Company', required=True,
                                  default=lambda self: self.env.company)
    purpose = fields.Text('Purpose', required=False)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
        ('issued', 'Issued')
    ], default='draft', tracking=True)
    approved_by = fields.Many2one('res.users', 'Approved By', readonly=True, tracking=True)
    approved_date = fields.Datetime('Approved Date', readonly=True)
    issue_id = fields.Many2one('petty.cash.issue', 'Cash Issue', readonly=True)
    advance_id = fields.Many2one('petty.cash.advance', 'Cash Advance', readonly=True)
    notes = fields.Text('Notes')
    voyage_id = fields.Many2one("voyage.voyage", string="Voyage")
    vessel_id = fields.Many2one(
        "account.analytic.account",
        string="Cost Center", required=True,
        domain="[('plan_id.plan_type', '=', 'cost'), ('company_id', '=', company_id)]"
    )
    raised_by = fields.Many2one("res.users", string="Raised By", default=lambda self: self.env.user)
    attachment_ids = fields.Many2many('ir.attachment', 'petty_cash_request_attachment_rel',
                                       'petty_cash_request_id', 'attachment_id', 'Attachments')

    @api.depends('line_ids.amount')
    def _compute_amount(self):
        for record in self:
            record.amount = sum(record.line_ids.mapped('amount'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].next_by_code("petty.cash.request") or "New"
        return super().create(vals_list)

    def action_submit(self):
        self.state = 'submitted'

    def action_approve(self):
        self.write({
            'state': 'approved',
            'approved_by': self.env.uid,
            'approved_date': fields.Datetime.now()
        })

    def action_reject(self):
        self.state = 'rejected'

    def action_draft(self):
        self.state = 'draft'

