# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError


class PettyCashFundRequisition(models.Model):
    _name = 'petty.cash.fund.requisition'
    _description = 'Petty Cash Fund Requisition'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char('Reference', required=True, copy=False, readonly=True, default='New')
    date = fields.Date('Requisition Date', required=True, default=fields.Date.context_today, tracking=True)
    company_id = fields.Many2one('res.company', 'Company', required=True,
                                 default=lambda self: self.env.company, tracking=True)
    employee_id = fields.Many2one('hr.employee', 'Employee',
                                  default=lambda self: self.env['hr.employee'].search([('user_id', '=', self.env.uid)], limit=1),
                                  tracking=True)
    created_by = fields.Many2one('res.users', 'Created By', readonly=True, copy=False,
                                 default=lambda self: self.env.user, tracking=True)
    vessel_id = fields.Many2one(
        'account.analytic.account',
        string='Vessel/Cost Center',
        required=True,
        domain="[('plan_id.root_id', '=', 'cost'), ('company_id', '=', company_id)]",
        tracking=True
    )
    line_ids = fields.One2many(
        'petty.cash.fund.requisition.line',
        'requisition_id',
        string='Requisition Lines',
        copy=True
    )
    total_budget = fields.Monetary('Total Budget', compute='_compute_totals', store=True)
    total_expenses_incurred = fields.Monetary('Total Expenses Incurred', compute='_compute_totals', store=True)
    total_amount = fields.Monetary('Total Amount Requested', compute='_compute_totals', store=True)
    currency_id = fields.Many2one('res.currency', 'Currency', required=True,
                                  default=lambda self: self.env.company.currency_id)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('approved', 'Approved'),
        ('partially_disbursed', 'Partially Disbursed'),
        ('disbursed', 'Disbursed'),
    ], default='draft', tracking=True, string='Status')
    notes = fields.Text('Notes')
    bill_ids = fields.Many2many('account.move', string='Bills', copy=False)
    payment_ids = fields.Many2many('account.payment', string='Payments', copy=False)
    bill_count = fields.Integer(compute='_compute_bill_count', string='Bill Count')
    payment_count = fields.Integer(compute='_compute_payment_count', string='Payment Count')
    settlement_line_ids = fields.One2many(
        'petty.cash.fund.requisition.settlement.line',
        compute='_compute_settlement_line_ids',
        string='Settlement Lines',
        readonly=True
    )
    total_settled_amount = fields.Monetary('Total Settled Amount', compute='_compute_settlement_totals', store=True)
    total_unsettled_balance = fields.Monetary('Total Unsettled Balance', compute='_compute_settlement_totals', store=True)
    all_lines_disbursed = fields.Boolean('All Lines Disbursed', store=False, default=False)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('petty.cash.fund.requisition') or 'New'
        return super().create(vals_list)

    @api.depends('line_ids.budget', 'line_ids.expenses_incurred', 'line_ids.amount')
    def _compute_totals(self):
        for record in self:
            record.total_budget = sum(record.line_ids.mapped('budget'))
            record.total_expenses_incurred = sum(record.line_ids.mapped('expenses_incurred'))
            record.total_amount = sum(record.line_ids.mapped('amount'))

    @api.depends('bill_ids')
    def _compute_bill_count(self):
        for rec in self:
            rec.bill_count = len(rec.bill_ids)

    @api.depends('payment_ids')
    def _compute_payment_count(self):
        for rec in self:
            rec.payment_count = len(rec.payment_ids)

    @api.depends('line_ids.settlement_line_ids')
    def _compute_settlement_line_ids(self):
        for rec in self:
            all_settlement_lines = rec.line_ids.mapped('settlement_line_ids')
            rec.settlement_line_ids = all_settlement_lines

    @api.depends('line_ids.settled_amount', 'line_ids.amount')
    def _compute_settlement_totals(self):
        for rec in self:
            rec.total_settled_amount = sum(rec.line_ids.mapped('settled_amount'))
            rec.total_unsettled_balance = sum(rec.line_ids.mapped('unsettled_balance'))

    def action_submit(self):
        if not self.line_ids:
            raise UserError(_('Please add at least one requisition line before submitting.'))
        for line in self.line_ids:
            if not line.journal_id:
                raise UserError(_('Please select a journal before submitting.'))
            if line.fund_type == 'payable' and not line.bill_id:
                raise UserError(_('Please tag a bill for all payable lines before submitting.'))
            if line.fund_type == 'advance' and not line.po_id and line.line_type != 'employee':
                raise UserError(_('Please tag a purchase order for all advance lines before submitting.'))
            if line.fund_type == 'advance' and not line.employee_id:
                raise UserError(_('Please select an employee for all advance lines before submitting.'))
        self.state = 'submitted'

    def action_approve(self):
        self.state = 'approved'

    def _prepare_line_data(self):
        self.ensure_one()
        line_data = []
        for line in self.line_ids:
            line_data.append({
                'particulars': line.particulars or '',
                'account_head_name': line.account_head_id.name or '',
                'fund_type': line.fund_type or '',
                'line_type': line.line_type or '',
                'employee_name': line.employee_id.name or '',
                'amount': line.amount,
            })
        return line_data

    def action_print_fund_requisition_html(self):
        self.ensure_one()
        return self.env.ref("petty_cash.action_report_fund_requisition_html").report_action(
            self, data={'selected_lines': self._prepare_line_data()}
        )

    def action_disburse(self):
        for rec in self:
            lines_to_process = rec.line_ids.filtered(lambda line: line.to_disburse and not line.disbursed)
            if not lines_to_process:
                raise UserError(_('No lines selected for disbursement.'))
            for line in lines_to_process:
                if line.fund_type == 'advance' and line.line_type == 'employee':
                    if not line.employee_id:
                        raise UserError(_("Employee is required for line: %s") % line.particulars)
                    if not line.signed_document:
                        raise UserError(_("Signed attachment is required for employee line: %s") % line.particulars)
                    employee_partner = line.employee_id.work_contact_id or line.employee_id.user_id.partner_id
                    if not employee_partner:
                        raise UserError(_("Employee '%s' must have a related contact or user partner for line: %s") % (line.employee_id.name, line.particulars))
                    rec._create_employee_payment(line, employee_partner)
                elif line.fund_type == 'advance' and line.line_type in ('po', 'tax'):
                    rec._create_payment(line)
                elif line.fund_type == 'payable':
                    rec._pay_bill(line)
                line.disbursed = True

            if all(l.disbursed for l in rec.line_ids):
                rec.state = 'disbursed'
            else:
                rec.state = 'partially_disbursed'

    def _create_employee_payment(self, line, partner):
        if not line.journal_id:
            raise UserError(_("Journal is required for employee advance lines."))

        payment_vals = {
            'payment_type': 'outbound',
            'partner_type': 'supplier',
            'partner_id': partner.id,
            'amount': line.amount,
            'currency_id': self.currency_id.id,
            'date': line.date,
            'journal_id': line.journal_id.id,
            'company_id': self.company_id.id,
            'memo': line.particulars,
            'check_advance_payment': True,
            'pay_adv_account_id': line.account_head_id.advance_account_id.id,
        }

        payment = self.env['account.payment'].create(payment_vals)
        self.payment_ids = [(4, payment.id)]

        payment.destination_account_id = line.account_head_id.advance_account_id.id
        payment.action_post()

        if self.vessel_id and payment.move_id:
            payment.move_id.cost_center_id = self.vessel_id.id
            for move_line in payment.move_id.line_ids:
                if move_line.account_id == line.account_head_id.advance_account_id:
                    move_line.analytic_distribution = {str(self.vessel_id.id): 100}

    def _pay_bill(self, line):
        if not line.bill_id:
            raise UserError(_("No bill is tagged for payable line: %s") % line.particulars)
        if not line.journal_id:
            raise UserError(_("Please select a payment journal for payable line: %s") % line.particulars)

        bill = line.bill_id
        payment_amount = line.amount

        payment_vals = {
            'payment_type': 'outbound',
            'partner_type': 'supplier',
            'partner_id': bill.partner_id.id,
            'amount': payment_amount,
            'currency_id': bill.currency_id.id,
            'date': line.date or fields.Date.context_today(self),
            'journal_id': line.journal_id.id,
            'company_id': self.company_id.id,
            'memo': bill.name,
        }

        payment = self.env['account.payment'].create(payment_vals)
        if payment:
            payment.action_post()
            bill.write({'matched_payment_ids': [(4, payment.id)], 'cost_center_id': self.vessel_id.id})

        if self.vessel_id and payment.move_id:
            payment.move_id.cost_center_id = self.vessel_id.id
            for move_line in payment.move_id.line_ids:
                if move_line.account_id.account_type not in ('asset_cash', 'asset_bank'):
                    move_line.analytic_distribution = {str(self.vessel_id.id): 100}

        self.payment_ids = [(4, payment.id)]
        # self.bill_ids = [(4, bill.id)]

    def _create_payment(self, line):
        if not line.journal_id:
            raise UserError(_("Journal is required for advance lines."))

        payment_vals = {
            'payment_type': 'outbound',
            'partner_type': 'supplier',
            'partner_id': line.po_id.partner_id.id,
            'amount': line.amount,
            'currency_id': self.currency_id.id,
            'date': line.date,
            'journal_id': line.journal_id.id,
            'company_id': self.company_id.id,
            'memo': line.particulars,
            'check_advance_payment': True,
            'po_order_id': line.po_id.id,
            'pay_adv_account_id': line.account_head_id.advance_account_id.id,
        }

        payment = self.env['account.payment'].create(payment_vals)
        self.payment_ids = [(4, payment.id)]

        payment.destination_account_id = line.account_head_id.advance_account_id.id
        payment.action_post()

        if self.vessel_id and payment.move_id:
            payment.move_id.cost_center_id = self.vessel_id.id
            for move_line in payment.move_id.line_ids:
                if move_line.account_id == line.account_head_id.advance_account_id:
                    move_line.analytic_distribution = {str(self.vessel_id.id): 100}

    def action_open_print_wizard(self):
        self.ensure_one()
        wizard = self.env['petty.cash.fund.requisition.print.wizard'].create({
            'requisition_id': self.id,
        })
        return {
            'name': _('Select Lines to Print'),
            'type': 'ir.actions.act_window',
            'res_model': 'petty.cash.fund.requisition.print.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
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

    def action_view_payments(self):
        self.ensure_one()
        return {
            'name': _('Payments'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.payment',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.payment_ids.ids)],
        }
