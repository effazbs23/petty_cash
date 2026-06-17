{
    'name': 'Petty Cash Management',
    'version': '18.0.1.0.0',
    'category': 'Accounting',
    'summary': 'Complete Petty Cash Management with Accounting Integration',
    'description': """
        Petty Cash Management System
        =============================
        * Cash Receive - Company provides cash to petty cashier
        * Cash Request - Employee requests petty cash
        * Cash Issue - Cashier issues cash against approved request
        * Advance Payment - Advance given for future expenses
        * Settlement - Employee submits bills and settles advance
        * Full Accounting Integration
    """,
    'author': 'Your Company',
    'depends': ['base', 'account', 'hr', 'portal',],
    'data': [
        'security/petty_cash_security.xml',
        'security/ir.model.access.csv',
        'data/sequence_data.xml',
        'views/account_head_views.xml',
        'views/account_journal_views.xml',
        'views/account_payment_views.xml',
        'views/petty_cash_fund_views.xml',
        'views/petty_cash_fund_requisition_print_wizard_views.xml',
        'views/petty_cash_fund_requisition_views.xml',
        'views/petty_cash_request_views.xml',
        'views/petty_cash_issue_views.xml',
        'views/petty_cash_advance_views.xml',
        'views/petty_cash_settlement_views.xml',
        'views/portal_menu.xml',
        'templates/portal_cash_request_form.xml',
        'templates/portal_my_cash_requests.xml',
        'templates/portal_cash_request_detail.xml',
        'reports/petty_cash_reports.xml',
        'reports/report_petty_cash_advance.xml',
        'reports/report_petty_cash_fund_requisition.xml',
        'reports/report_petty_cash_fund_requisition_settlement.xml',
        'views/petty_cash_advance_report.xml',
        'views/petty_cash_fund_requisition_report.xml',
        'views/petty_cash_fund_requisition_settlement_report.xml',
        'views/petty_cash_fund_requisition_settlement_views.xml',
        'views/petty_cash_menus.xml',

    ],
    'assets': {
        'web.assets_frontend': [
            'petty_cash/static/src/js/cash_request_form.js',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
