# -*- coding: utf-8 -*-

from odoo import models, fields, api


class AccountHead(models.Model):
    _name = 'account.head'
    _description = 'Account Head'

    name = fields.Char('Name', required=True)
    company_id = fields.Many2one('res.company', 'Company', required=True, default=lambda self: self.env.company)
    account_id = fields.Many2one('account.account', 'Expense Account', required=True)
    advance_account_id = fields.Many2one('account.account', 'Advance Account', required=True)
    payable_account_id = fields.Many2one('account.account', 'Payable Account', required=True)
