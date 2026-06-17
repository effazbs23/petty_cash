from odoo import models, fields, api,_
from odoo.exceptions import UserError


class PettyCashIssue(models.Model):
    _name = 'petty.cash.issue'
    _description = 'Petty Cash Issue'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char('Reference', required=True, copy=False, readonly=True, default='New')
    date = fields.Date('Issue Date', required=True, default=fields.Date.context_today, tracking=True)
    request_id = fields.Many2one('petty.cash.request', 'Cash Request',
                                 domain=[('state', '=', 'approved')])
    employee_id = fields.Many2one('hr.employee', 'Employee', required=True, tracking=True)
    cashier_id = fields.Many2one('res.users', 'Issued By', required=True,
                                 default=lambda self: self.env.uid, tracking=True)
    amount = fields.Monetary('Amount', required=True, tracking=True)
    currency_id = fields.Many2one('res.currency', 'Currency', required=True,
                                  default=lambda self: self.env.company.currency_id)
    company_id = fields.Many2one('res.company', 'Company', required=True,
                                 default=lambda self: self.env.company)
    petty_cash_account_id = fields.Many2one('account.account', 'Petty Cash Account', required=True,
                                            domain=[('account_type', '=', 'asset_current')])
    receivable_account_id = fields.Many2one('account.account', 'Employee Receivable Account', required=True,
                                            )
    move_id = fields.Many2one('account.move', 'Journal Entry', readonly=True, copy=False)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('posted', 'Posted'),
        ('settled', 'Settled'),
        ('cancelled', 'Cancelled')
    ], default='draft', tracking=True)
    purpose = fields.Text('Purpose', required=True)
    notes = fields.Text('Notes')

    fund_id = fields.Many2one('petty.cash.fund', 'Fund', required=True,
                              domain="[('cashier_id', '=', cashier_id), ('state', '=', 'posted')]",
                              tracking=True)
    fund_balance = fields.Monetary('Fund Balance', related='fund_id.balance', readonly=True)


    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('petty.cash.issue') or _('New')
        return super().create(vals_list)

    @api.onchange('request_id')
    def _onchange_request_id(self):
        if self.request_id:
            self.employee_id = self.request_id.employee_id
            self.amount = self.request_id.amount
            self.purpose = self.request_id.purpose

    @api.onchange('fund_id')
    def _onchange_fund_id(self):
        if self.fund_id:
            self.cashier_id = self.fund_id.cashier_id
            self.petty_cash_account_id = self.fund_id.petty_cash_account_id

    def action_post(self):
        for rec in self:

            # Validate fund balance
            if rec.amount > rec.fund_id.balance:
                raise UserError(_('Insufficient fund balance. Available: %s, Requested: %s') %
                                (rec.fund_id.balance, rec.amount))
            related_partner = rec.employee_id.work_contact_id | rec.employee_id.user_id.partner_id
            move_lines = [
                (0, 0, {
                    'name': f'Cash Issue: {rec.name}',
                    'account_id': rec.receivable_account_id.id,
                    'debit': rec.amount,
                    'credit': 0.0,
                    'partner_id': related_partner.id if related_partner else False,
                }),
                (0, 0, {
                    'name': f'Cash Issue: {rec.name}',
                    'account_id': rec.petty_cash_account_id.id,
                    'debit': 0.0,
                    'credit': rec.amount,
                })
            ]

            move_vals = {
                'journal_id': self.env['account.journal'].search([('type', '=', 'general')], limit=1).id,
                'date': rec.date,
                'ref': rec.name,
                'line_ids': move_lines,
            }

            move = self.env['account.move'].create(move_vals)
            move.action_post()
            rec.move_id = move.id
            rec.state = 'posted'

            rec.fund_id._compute_balance()

            if rec.request_id:
                rec.request_id.write({
                    'state': 'issued',
                    'issue_id': rec.id
                })

    def action_cancel(self):
        for rec in self:
            if rec.move_id and rec.move_id.state == 'posted':
                rec.move_id.button_draft()
                rec.move_id.button_cancel()
            rec.state = 'cancelled'

    def action_draft(self):
        self.state = 'draft'
