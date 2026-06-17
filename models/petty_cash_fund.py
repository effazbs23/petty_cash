from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from datetime import datetime


class PettyCashFund(models.Model):
    _name = 'petty.cash.fund'
    _description = 'Petty Cash Fund'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char('Reference', required=True, copy=False, readonly=True, default='New')
    date = fields.Date('Date', required=True, default=fields.Date.context_today, tracking=True)
    cashier_id = fields.Many2one('res.users', 'Cashier', required=True, tracking=True)
    amount = fields.Monetary('Amount', required=True, tracking=True)
    currency_id = fields.Many2one('res.currency', 'Currency', required=True,
                                  default=lambda self: self.env.company.currency_id)
    company_id = fields.Many2one('res.company', 'Company', required=True,
                                 default=lambda self: self.env.company)
    journal_id = fields.Many2one('account.journal', 'Source Journal',
                                 domain=[('type', 'in', ['cash', 'bank'])])

    desc_journal_id = fields.Many2one('account.journal', 'Destination Journal', required=True,
                                 domain=[('type', 'in', ['cash'])])

    petty_cash_account_id = fields.Many2one('account.account'
                                            , 'Petty Cash Account',
                                            )
    move_id = fields.Many2one('account.move', 'Journal Entry', readonly=True, copy=False)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('posted', 'Posted'),
        ('cancelled', 'Cancelled')
    ], default='draft', tracking=True)
    notes = fields.Text('Notes')
    balance = fields.Monetary('Current Balance', compute='_compute_balance', store=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('petty.cash.fund') or 'New'
        return super().create(vals_list)

    @api.depends('desc_journal_id', 'desc_journal_id.default_account_id', 'desc_journal_id.default_account_id.current_balance')
    def _compute_balance(self):
        for rec in self:
            # Fetch balance from destination journal's default account
            if rec.desc_journal_id and rec.desc_journal_id.default_account_id:
                account = rec.desc_journal_id.default_account_id
                rec.balance = account.current_balance
            else:
                rec.balance = 0.0

    def action_confirm(self):
        self.state = 'confirmed'

    def action_post(self):
        for rec in self:

            misc_journal = self.env['account.journal'].search([
                ('name', '=', 'Miscellaneous Operations'),
                ('company_id', '=', rec.company_id.id),
            ], limit=1)

            if not misc_journal:
                raise UserError(_('Miscellaneous Operations journal not found.'))

            move_lines = [
                (0, 0, {
                    'name': f'Petty Cash Fund: {rec.name}',
                    'account_id': rec.desc_journal_id.default_account_id.id,
                    'debit': rec.amount,
                    'credit': 0.0,
                    'partner_id': rec.cashier_id.partner_id.id if rec.cashier_id.partner_id else False,
                }),
                (0, 0, {
                    'name': f'Petty Cash Fund: {rec.name}',
                    'account_id': rec.journal_id.default_account_id.id,
                    'debit': 0.0,
                    'credit': rec.amount,
                })
            ]

            move_vals = {
                'journal_id': misc_journal.id,
                'date': rec.date,
                'ref': rec.name,
                'line_ids': move_lines,
            }

            move = self.env['account.move'].create(move_vals)
            move.action_post()
            rec.move_id = move.id
            rec.petty_cash_account_id = rec.desc_journal_id.default_account_id.id
            rec.state = 'posted'

    def action_cancel(self):
        for rec in self:
            if rec.move_id and rec.move_id.state == 'posted':
                rec.move_id.button_draft()
                rec.move_id.button_cancel()
            rec.state = 'cancelled'

    def action_draft(self):
        self.state = 'draft'

    def action_view_cashier_balance(self):
        """Open cashier balance report"""
        return {
            'name': 'Cashier Balance Report',
            'type': 'ir.actions.act_window',
            'res_model': 'petty.cash.fund',
            'view_mode': 'pivot,graph',
            'domain': [('state', '=', 'posted')],
            'context': {
                'group_by': ['cashier_id'],
            }
        }

    def action_open_journal_entry(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Journal Entry',
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': self.move_id.id,
            'target': 'current',
        }
