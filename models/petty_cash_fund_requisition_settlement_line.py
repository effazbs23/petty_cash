# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class PettyCashFundRequisitionSettlementLine(models.Model):
    _name = 'petty.cash.fund.requisition.settlement.line'
    _description = 'Petty Cash Fund Requisition Settlement Line'
    _order = 'settlement_id, id'

    settlement_id = fields.Many2one(
        'petty.cash.fund.requisition.settlement',
        string='Settlement',
        required=True,
        ondelete='cascade'
    )
    advance_line_id = fields.Many2one(
        'petty.cash.fund.requisition.line',
        string='Advance Line',
        required=True,
        readonly=True,
        domain="[('requisition_id', '=', parent.fund_requisition_id), ('fund_type', '=', 'advance'), ('settlement_state', '!=', 'fully_settled'), ('company_id', '=', parent.company_id)]"
    )
    particulars = fields.Text(related='advance_line_id.particulars', readonly=True)
    advance_amount = fields.Monetary(related='advance_line_id.amount', readonly=True)
    unsettled_balance = fields.Monetary(related='advance_line_id.unsettled_balance', readonly=True)
    settled_amount = fields.Monetary('Settlement Amount', required=True)
    journal_id = fields.Many2one(
        'account.journal',
        string='Journal',
        required=True,
        domain="[('type', 'in', ('bank', 'cash')), ('company_id', '=', company_id)]"
    )
    currency_id = fields.Many2one('res.currency', related='settlement_id.currency_id', store=True)
    company_id = fields.Many2one('res.company', related='settlement_id.company_id', store=True)

    @api.constrains('settled_amount', 'advance_line_id')
    def _check_settled_amount(self):
        for line in self:
            if line.settled_amount <= 0:
                raise ValidationError(_('Settlement amount must be greater than zero.'))
            if line.settled_amount > line.advance_line_id.unsettled_balance:
                raise ValidationError(
                    _('Settlement amount (%.2f) cannot exceed the unsettled balance (%.2f).') %
                    (line.settled_amount, line.advance_line_id.unsettled_balance)
                )
