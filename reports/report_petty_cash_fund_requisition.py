from odoo import api, models


class ReportPettyCashFundRequisition(models.AbstractModel):
    _name = 'report.petty_cash.report_petty_cash_fund_requisition'
    _description = 'Petty Cash Fund Requisition Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        active_id = data['context'].get('active_id')
        if active_id:
            docs = self.env['petty.cash.fund.requisition'].browse(data['context'].get('active_id'))
        return {
            'docs': docs,
            'data': data or {},
        }
