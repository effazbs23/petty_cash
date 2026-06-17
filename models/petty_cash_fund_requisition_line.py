# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError


class PettyCashFundRequisitionLine(models.Model):
    _name = 'petty.cash.fund.requisition.line'
    _description = 'Petty Cash Fund Requisition Line'
    _order = 'requisition_id, id'
    _rec_name = 'particulars'

    requisition_id = fields.Many2one(
        'petty.cash.fund.requisition',
        string='Fund Requisition',
        required=True,
        ondelete='cascade'
    )
    particulars = fields.Text('Particulars/Description', required=True)
    account_head_id = fields.Many2one('account.head', 'Account Head', required=True,
                                       domain="[('company_id', '=', company_id)]")
    budget = fields.Monetary('Budget', currency_field='currency_id', required=True)
    expenses_incurred = fields.Monetary('Expenses Incurred', currency_field='currency_id', default=0.0)
    amount = fields.Monetary('Amount Requested', currency_field='currency_id', required=True)
    remarks = fields.Text('Remarks')
    currency_id = fields.Many2one('res.currency', related='requisition_id.currency_id', store=True)
    company_id = fields.Many2one('res.company', related='requisition_id.company_id', store=True)
    vessel_id = fields.Many2one(related='requisition_id.vessel_id', store=True)
    fund_type = fields.Selection(selection=[('advance', 'Advance'), ('payable', 'Payable')], required=True)
    line_type = fields.Selection([
        ('po', 'PO'),
        ('tax', 'Tax'),
        ('employee', 'Employee'),
    ], string='Line Type', default='po')
    po_id = fields.Many2one(
        'purchase.order', string='Purchase Order',
        domain="[('state', 'in', ('purchase', 'done')), ('company_id', '=', company_id), ('is_hsd_po', '=', True), ('invoice_status', '!=', 'invoiced')]"
    )
    voyage_id = fields.Many2one('voyage.voyage', string='Voyage',
                                 domain="[('cost_center_id', '=', vessel_id), ('company_id', '=', company_id)]")
    from_month = fields.Date(string='From Month')
    to_month = fields.Date(string='To Month')
    journal_id = fields.Many2one('account.journal', string='Journal',
                                  domain="[('type', 'in', ('bank', 'cash')), ('company_id', '=', company_id)]")
    bill_id = fields.Many2one(
        'account.move',
        string='Bill',
        domain="[('move_type', 'in', ('in_invoice', 'in_refund')), ('state', '=', 'posted'), ('company_id', '=', company_id)]"
    )
    date = fields.Date(string='Date')
    employee_id = fields.Many2one('hr.employee', string='Employee')
    signed_document = fields.Binary(attachment=True)
    signed_document_name = fields.Char('Document Name')
    settled_amount = fields.Monetary('Settled Amount', default=0.0, store=True)
    settlement_state = fields.Selection([
        ('not_settled', 'Not Settled'),
        ('partially_settled', 'Partially Settled'),
        ('fully_settled', 'Fully Settled'),
    ], string='Settlement State', compute='_compute_settlement_state', store=True)
    settlement_line_ids = fields.One2many(
        'petty.cash.fund.requisition.settlement.line',
        'advance_line_id',
        string='Settlement Lines',
        readonly=True
    )
    unsettled_balance = fields.Monetary('Unsettled Balance', compute='_compute_unsettled_balance', store=True)
    to_disburse = fields.Boolean('To Disburse', default=False)
    disbursed = fields.Boolean('Disbursed', default=False, readonly=True, copy=False)

    @api.depends('settled_amount', 'amount')
    def _compute_settlement_state(self):
        for line in self:
            if line.settled_amount <= 0:
                line.settlement_state = 'not_settled'
            elif line.settled_amount >= line.amount:
                line.settlement_state = 'fully_settled'
            else:
                line.settlement_state = 'partially_settled'

    @api.depends('settled_amount', 'amount')
    def _compute_unsettled_balance(self):
        for line in self:
            line.unsettled_balance = max(0, line.amount - line.settled_amount)

    @api.constrains('budget', 'expenses_incurred', 'amount')
    def _check_amounts(self):
        for line in self:
            if line.budget < 0:
                raise ValidationError(_('Budget amount cannot be negative.'))
            if line.expenses_incurred < 0:
                raise ValidationError(_('Expenses incurred cannot be negative.'))
            if line.amount < 0:
                raise ValidationError(_('Amount requested cannot be negative.'))
            if line.expenses_incurred > line.budget:
                raise ValidationError(
                    _('Expenses incurred (%.2f) cannot exceed the budget (%.2f).') %
                    (line.expenses_incurred, line.budget)
                )

    @api.constrains('fund_type', 'employee_id')
    def _check_employee_for_advance(self):
        for line in self:
            if line.fund_type == 'advance' and not line.employee_id:
                raise ValidationError(_('Employee is required for all advance type lines.'))

    def _check_state_before_write(self):
        for line in self:
            if line.requisition_id.state in ('submitted', 'approved', 'disbursed', 'partially_disbursed'):
                raise UserError(_('Cannot add or modify lines when the requisition is in %s state.') % line.requisition_id.state)

    # @api.model_create_multi
    # def create(self, vals_list):
    #     for vals in vals_list:
    #         req = self.env['petty.cash.fund.requisition'].browse(vals.get('requisition_id'))
    #         if req.state in ('submitted', 'approved', 'disbursed'):
    #             raise UserError(_('Cannot add lines when the requisition is in %s state.') % req.state)
    #     return super().create(vals_list)

    def unlink(self):
        for line in self:
            if line.requisition_id.state in ('submitted', 'approved', 'disbursed', 'partially_disbursed'):
                raise UserError(_('Cannot delete lines when the requisition is in %s state.') % line.requisition_id.state)
        return super().unlink()

    # def write(self, vals):
    #     if 'requisition_id' in vals:
    #         for line in self:
    #             if line.requisition_id.state in ('submitted', 'approved', 'disbursed', 'partially_disbursed'):
    #                 raise UserError(_('Cannot move lines to another requisition when the current requisition is in %s state.') % line.requisition_id.state)
    #         new_req = self.env['petty.cash.fund.requisition'].browse(vals['requisition_id'])
    #         if new_req.state in ('submitted', 'approved', 'disbursed'):
    #             raise UserError(_('Cannot move lines to a requisition in %s state.') % new_req.state)
    #     return super().write(vals)

    @api.onchange('bill_id')
    def _onchange_bill_id(self):
        """When a bill is selected (payable type), auto-populate amount from bill's residual amount."""
        if self.fund_type == 'payable' and self.bill_id:
            self.amount = self.bill_id.amount_residual
            if self.bill_id.invoice_date:
                self.date = self.bill_id.invoice_date

    @api.onchange('fund_type')
    def _onchange_fund_type(self):
        if self.fund_type == 'advance':
            self.bill_id = False
        else:
            self.line_type = False
            self.po_id = False
            self.employee_id = False

    @api.onchange('po_id')
    def _onchange_po_id(self):
        if self.fund_type == 'advance' and self.po_id:
            if self.line_type == 'po':
                self.amount = self.po_id.amount_untaxed
            elif self.line_type == 'tax':
                self.amount = self.po_id.amount_tax

    @api.onchange('line_type')
    def _onchange_line_type(self):
        if self.fund_type == 'advance' and self.po_id:
            if self.line_type == 'po':
                self.amount = self.po_id.amount_untaxed
            elif self.line_type == 'tax':
                self.amount = self.po_id.amount_tax

    @api.onchange('budget', 'expenses_incurred')
    def _onchange_budget_expenses(self):
        if self.budget and self.expenses_incurred:
            remaining = self.budget - self.expenses_incurred
            if remaining > 0:
                self.amount = remaining
