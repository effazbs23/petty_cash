# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError


class PettyCashFundRequisitionSettlement(models.Model):
    _name = 'petty.cash.fund.requisition.settlement'
    _description = 'Petty Cash Fund Requisition Settlement'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char('Reference', required=True, copy=False, readonly=True, default='New')
    date = fields.Date('Settlement Date', required=True, default=fields.Date.context_today, tracking=True)
    employee_id = fields.Many2one(
        'hr.employee', 'Employee', required=True, tracking=True,
        default=lambda self: self.env['hr.employee'].search([('user_id', '=', self.env.uid)], limit=1)
    )
    fund_requisition_id = fields.Many2one(
        'petty.cash.fund.requisition',
        'Fund Requisition Advance',
        domain="[('id', 'in', available_fund_requisition_ids)]"
    )
    available_fund_requisition_ids = fields.Many2many(
        'petty.cash.fund.requisition',
        compute='_compute_available_fund_requisitions',
        string='Available Fund Requisitions',
    )
    company_id = fields.Many2one('res.company', 'Company', required=True,
                                 default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', 'Currency', required=True,
                                  default=lambda self: self.env.company.currency_id)
    vessel_id = fields.Many2one(
        'account.analytic.account',
        string='Cost Center',
        domain="[('plan_id.plan_type', '=', 'cost'), ('company_id', '=', company_id)]"
    )
    settlement_mode = fields.Selection([
        ('partial', 'Partial Settlement'),
        ('full', 'Full Settlement'),
    ], string='Settlement Mode', default='partial', required=True, tracking=True)
    line_ids = fields.One2many(
        'petty.cash.fund.requisition.settlement.line',
        'settlement_id',
        string='Settlement Lines',
        copy=True
    )
    bill_ids = fields.Many2many(
        'account.move',
        string='Bills',
        domain="[('id', 'in', available_bill_ids)]"
    )
    available_bill_ids = fields.Many2many(
        'account.move',
        compute='_compute_available_bills',
        string='Available Bills',
        help='Bills available for tagging: unpaid, posted, same company'
    )
    total_advance_amount = fields.Monetary('Total Advance Amount', compute='_compute_totals', store=True)
    total_bill_amount = fields.Monetary('Total Bill Amount', compute='_compute_totals', store=True)
    refund_amount = fields.Monetary('Refund to Company', compute='_compute_refund', store=True)
    additional_payment = fields.Monetary('Additional Payment to Employee', compute='_compute_refund', store=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('posted', 'Posted'),
        ('cancelled', 'Cancelled'),
    ], default='draft', tracking=True)
    move_id = fields.Many2one('account.move', 'Journal Entry', readonly=True, copy=False,
                              help='Last journal entry created during posting')
    move_ids = fields.Many2many('account.move', 'pcfr_settlement_move_rel', 'settlement_id', 'move_id',
                                'Journal Entries', readonly=True, copy=False)
    payment_ids = fields.Many2many('account.payment', 'pcfr_settlement_payment_rel', 'settlement_id', 'payment_id',
                                   'Payments', readonly=True, copy=False)
    notes = fields.Text('Notes')
    signed_settlement_document = fields.Binary(attachment=True)
    signed_settlement_document_name = fields.Char('Document Name')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('petty.cash.fund.requisition.settlement') or 'New'
        return super().create(vals_list)

    @api.depends('employee_id', 'company_id')
    def _compute_available_fund_requisitions(self):
        for rec in self:
            if rec.employee_id and rec.company_id:
                matching_lines = rec.env['petty.cash.fund.requisition.line'].search([
                    ('fund_type', '=', 'advance'),
                    ('line_type', '=', 'employee'),
                    ('employee_id', '=', rec.employee_id.id),
                    ('settlement_state', '!=', 'fully_settled'),
                ])
                rec.available_fund_requisition_ids = matching_lines.mapped('requisition_id').filtered(
                    lambda r: r.state == 'disbursed' and r.company_id == rec.company_id
                )
            else:
                rec.available_fund_requisition_ids = False

    @api.depends('employee_id', 'company_id')
    def _compute_available_bills(self):
        for rec in self:
            related_partner = rec.employee_id.work_contact_id | rec.employee_id.user_id.partner_id
            if rec.employee_id and related_partner:
                domain = [
                    ('move_type', '=', 'in_invoice'),
                    ('partner_id', '=', related_partner.id),
                    ('payment_state', 'in', ('not_paid', 'partial')),
                    ('state', '=', 'posted')
                ]
                rec.available_bill_ids = self.env['account.move'].search(domain)
            else:
                rec.available_bill_ids = False

    @api.depends('line_ids.settled_amount', 'bill_ids.amount_total')
    def _compute_totals(self):
        for rec in self:
            rec.total_advance_amount = sum(rec.line_ids.mapped('settled_amount'))
            rec.total_bill_amount = sum(rec.bill_ids.mapped('amount_total'))

    @api.depends('total_advance_amount', 'total_bill_amount')
    def _compute_refund(self):
        for rec in self:
            difference = (rec.total_advance_amount or 0.0) - (rec.total_bill_amount or 0.0)
            if difference > 0:
                rec.refund_amount = difference
                rec.additional_payment = 0.0
            else:
                rec.refund_amount = 0.0
                rec.additional_payment = abs(difference)

    @api.onchange('fund_requisition_id')
    def _onchange_fund_requisition_id(self):
        if self.fund_requisition_id:
            self.line_ids = [(5, 0, 0)]
            advance_lines = self.fund_requisition_id.line_ids.filtered(
                lambda
                    l: l.fund_type == 'advance' and l.settlement_state != 'fully_settled' and l.line_type == 'employee' and l.employee_id == self.employee_id
            )
            for adv_line in advance_lines:
                self.line_ids = [(0, 0, {
                    'advance_line_id': adv_line.id,
                    'settled_amount': adv_line.unsettled_balance,
                })]
        else:
            self.line_ids = [(5, 0, 0)]

    @api.onchange('settlement_mode')
    def _onchange_settlement_mode(self):
        if self.settlement_mode == 'full':
            for line in self.line_ids:
                line.settled_amount = line.advance_line_id.unsettled_balance

    def action_submit(self):
        if not self.line_ids:
            raise UserError(_('Please add at least one settlement line.'))
        if not self.bill_ids:
            raise UserError(_('Please add at least one bill for settlement.'))
        self.state = 'submitted'

    def action_post(self):
        for rec in self:
            if not rec.signed_settlement_document:
                raise UserError(_('Please attach a signed settlement document before posting.'))
            if not rec.line_ids:
                raise UserError(_('Please add at least one settlement line.'))
            if not rec.bill_ids:
                raise UserError(_('Please add at least one bill for settlement.'))
            for line in rec.line_ids:
                if not line.journal_id:
                    raise UserError(_('Please select a journal for line: %s') % line.particulars)
                if line.settled_amount <= 0:
                    raise UserError(_('Settlement amount must be greater than zero for line: %s') % line.particulars)
            rec._post_settlement()

    def _post_settlement(self):
        self.ensure_one()
        employee_partner = self.employee_id.work_contact_id or self.employee_id.user_id.partner_id
        if not employee_partner:
            raise UserError(_('Employee must have a related user and partner.'))

        analytic_distribution = {str(self.vessel_id.id): 100} if self.vessel_id else {}

        bills_remaining = {bill.id: bill.amount_total for bill in self.bill_ids}
        all_moves = self.env['account.move']
        all_payments = self.env['account.payment']

        for line in self.line_ids:
            advance_line = line.advance_line_id
            advance_account = advance_line.account_head_id.advance_account_id
            settled_amount = line.settled_amount

            allocated_bills = {}
            remaining_to_allocate = settled_amount

            for bill in self.bill_ids:
                if remaining_to_allocate <= 0.01:
                    break
                bill_remaining = bills_remaining.get(bill.id, 0)
                if bill_remaining <= 0.01:
                    continue
                allocate = min(remaining_to_allocate, bill_remaining)
                allocated_bills[bill.id] = allocate
                bills_remaining[bill.id] -= allocate
                remaining_to_allocate -= allocate

            allocated_total = sum(allocated_bills.values())

            if self.settlement_mode == 'partial':
                actual_settlement = min(settled_amount, allocated_total)
                cash_adjustment = allocated_total - actual_settlement if allocated_total > actual_settlement else 0
                refund_amount = 0
            else:
                actual_settlement = settled_amount
                cash_adjustment = allocated_total - actual_settlement if allocated_total > actual_settlement else 0
                refund_amount = actual_settlement - allocated_total if actual_settlement > allocated_total else 0

            move_lines = []

            move_lines.append((0, 0, {
                'name': f'Settlement: {self.name} - Clear Advance {advance_line.particulars}',
                'account_id': advance_account.id,
                'debit': 0.0,
                'credit': actual_settlement,
                'partner_id': employee_partner.id,
                'analytic_distribution': analytic_distribution if analytic_distribution else None,
            }))

            for bill_id, amount in allocated_bills.items():
                bill = self.env['account.move'].browse(bill_id)
                bill_payable = bill.line_ids.filtered(
                    lambda l: l.account_id.account_type == 'liability_payable'
                )
                if bill_payable:
                    move_lines.append((0, 0, {
                        'name': f'Settlement: {self.name} - Pay Bill {bill.name}',
                        'account_id': bill_payable[0].account_id.id,
                        'debit': amount,
                        'credit': 0.0,
                        'partner_id': bill.partner_id.id,
                        'analytic_distribution': analytic_distribution if analytic_distribution else None,
                    }))

            if refund_amount > 0.01:
                cash_account = line.journal_id.default_account_id
                if not cash_account:
                    raise UserError(_('Journal %s must have a default account configured.') % line.journal_id.name)
                move_lines.append((0, 0, {
                    'name': f'Settlement: {self.name} - Refund to Company',
                    'account_id': cash_account.id,
                    'debit': refund_amount,
                    'credit': 0.0,
                    'partner_id': employee_partner.id,
                    'analytic_distribution': analytic_distribution if analytic_distribution else None,
                }))

            if cash_adjustment > 0.01:
                cash_account = line.journal_id.default_account_id
                if not cash_account:
                    raise UserError(_('Journal %s must have a default account configured.') % line.journal_id.name)
                move_lines.append((0, 0, {
                    'name': f'Settlement: {self.name} - Additional Payment to Employee',
                    'account_id': cash_account.id,
                    'debit': 0.0,
                    'credit': cash_adjustment,
                    'partner_id': employee_partner.id,
                    'analytic_distribution': analytic_distribution if analytic_distribution else None,
                }))

            move_vals = {
                'journal_id': line.journal_id.id,
                'date': self.date,
                'ref': f'{self.name} - {advance_line.particulars}',
                'line_ids': move_lines,
                'company_id': self.company_id.id,
            }
            move = self.env['account.move'].create(move_vals)
            move.action_post()
            all_moves |= move

            payment_vals = {
                'partner_id': employee_partner.id,
                'amount': allocated_total,
                'journal_id': line.journal_id.id,
                'date': self.date,
                'memo': f'Settlement: {self.name} - {advance_line.particulars}',
                'payment_type': 'outbound',
                'company_id': self.company_id.id,
            }
            payment = self.env['account.payment'].create(payment_vals)
            payment.write({'move_id': move.id})
            payment.action_post()
            all_payments |= payment

            for bill_id, amount in allocated_bills.items():
                bill = self.env['account.move'].browse(bill_id)
                bill.write({'matched_payment_ids': [(4, payment.id)]})
                bill_payable = bill.line_ids.filtered(
                    lambda l: l.account_id.account_type == 'liability_payable' and not l.reconciled
                )
                settlement_payable = move.line_ids.filtered(
                    lambda l: l.account_id.account_type == 'liability_payable'
                )
                if bill_payable and settlement_payable:
                    (bill_payable + settlement_payable).reconcile()

            advance_line.settled_amount += actual_settlement
            advance_line.invalidate_recordset(['settlement_state', 'unsettled_balance'])

        self.move_ids = [(6, 0, all_moves.ids)]
        if all_moves:
            self.move_id = all_moves[-1].id
        self.payment_ids = [(6, 0, all_payments.ids)]

        self.state = 'posted'

    def action_cancel(self):
        for rec in self:
            for move in rec.move_ids:
                if move.state == 'posted':
                    move.button_draft()
                    move.button_cancel()
            for payment in rec.payment_ids:
                if payment.state == 'posted':
                    payment.action_draft()
                    payment.cancel()
            for line in rec.line_ids:
                advance_line = line.advance_line_id
                advance_line.settled_amount -= line.settled_amount
                advance_line.invalidate_recordset(['settlement_state', 'unsettled_balance'])
            rec.state = 'cancelled'

    def action_draft(self):
        self.state = 'draft'

    def action_open_journal_entry(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Journal Entries',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.move_ids.ids)],
            'target': 'current',
        }

    def action_view_payments(self):
        self.ensure_one()
        return {
            'name': _('Payments'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.payment',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.payment_ids.ids)],
        }

    def action_view_bills(self):
        self.ensure_one()
        return {
            'name': _('Bills'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.bill_ids.ids)],
            'context': {'default_move_type': 'in_invoice'},
        }
