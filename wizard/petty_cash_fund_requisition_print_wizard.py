# -*- coding: utf-8 -*-
from odoo import models, fields, api


class PettyCashFundRequisitionPrintWizard(models.TransientModel):
    _name = 'petty.cash.fund.requisition.print.wizard'
    _description = 'Petty Cash Fund Requisition Print Wizard'

    requisition_id = fields.Many2one('petty.cash.fund.requisition', required=True, readonly=True)
    line_ids = fields.One2many('petty.cash.fund.requisition.print.wizard.line', 'wizard_id', string='Lines')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('requisition_id') and 'line_ids' not in vals:
                requisition = self.env['petty.cash.fund.requisition'].browse(vals['requisition_id'])
                vals['line_ids'] = [(0, 0, {
                    'requisition_line_id': line.id,
                    'particulars': line.particulars,
                    'amount': line.amount,
                    'to_print': False,
                }) for line in requisition.line_ids]
        return super().create(vals_list)

    def _prepare_line_data(self, lines):
        line_data = []
        for line in lines:
            line_data.append({
                'particulars': line.particulars or '',
                'account_head_name': line.account_head_id.name or '',
                'fund_type': line.fund_type or '',
                'line_type': line.line_type or '',
                'employee_name': line.employee_id.name or '',
                'amount': line.amount,
            })
        return line_data

    def action_print(self):
        self.ensure_one()
        selected_lines = self.line_ids.filtered('to_print')
        if not selected_lines:
            return {'type': 'ir.actions.act_window_close'}
        line_data = self._prepare_line_data(selected_lines.mapped('requisition_line_id'))
        report = self.env.ref("petty_cash.action_report_fund_requisition_html")
        return report.report_action(self.requisition_id, data={'selected_lines': line_data})

    def action_print_all(self):
        self.ensure_one()
        line_data = self._prepare_line_data(self.requisition_id.line_ids)
        report = self.env.ref("petty_cash.action_report_fund_requisition_html")
        return report.report_action(self.requisition_id, data={'selected_lines': line_data})


class PettyCashFundRequisitionPrintWizardLine(models.TransientModel):
    _name = 'petty.cash.fund.requisition.print.wizard.line'
    _description = 'Petty Cash Fund Requisition Print Wizard Line'

    wizard_id = fields.Many2one('petty.cash.fund.requisition.print.wizard', required=True, ondelete='cascade')
    requisition_line_id = fields.Many2one('petty.cash.fund.requisition.line', required=True)
    particulars = fields.Text('Particulars')
    amount = fields.Monetary('Amount', currency_field='currency_id')
    to_print = fields.Boolean('Print', default=False)
    currency_id = fields.Many2one('res.currency', related='requisition_line_id.currency_id')
