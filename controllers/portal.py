import base64

from odoo import fields, http
from odoo.http import request

from odoo.addons.portal.controllers.portal import CustomerPortal


class PettyCashPortal(http.Controller):
    @http.route(["/my/cash_requests"], type="http", auth="user", website=True)
    def my_cash_requests(self, **kw):
        """List all cash requests"""
        uid = request.uid
        employee = (
            request.env["hr.employee"]
            .sudo()
            .search([("portal_user_id", "=", uid)], limit=1)
        )

        if not employee:
            return request.render("petty_cash.portal_no_employee", {})

        cash_requests = (
            request.env["petty.cash.request"]
            .sudo()
            .search([("employee_id", "=", employee.id)])
        )

        return request.render(
            "petty_cash.portal_my_cash_requests",
            {
                "cash_requests": cash_requests,
            },
        )

    @http.route(["/cash_request/new"], type="http", auth="user", website=True)
    def cash_request_form(self, **kw):
        """Show form to create new cash request"""
        user = request.env.user
        employee = (
            request.env["hr.employee"]
            .sudo()
            .search([("portal_user_id", "=", user.id)], limit=1)
        )

        if not employee:
            return request.render("petty_cash.portal_no_employee", {})

        company_ids = user.company_ids.ids
        vessel_records = (
            request.env["account.analytic.account"]
            .sudo()
            .search(
                [("plan_type", "=", "cost"), ("company_id", "in", company_ids)],
                limit=1000,
            )
        )
        vessels = [
            {
                "id": v.id,
                "name": v.complete_name or v.name,
                "company_id": v.company_id.id,
            }
            for v in vessel_records
        ]
        context = {
            "companies": user.company_ids,
            "default_company": user.company_id,
            "currencies": request.env["res.currency"].sudo().search([]),
            "vessels": vessels,
            "employee": employee,
            "today": fields.Date.today(),
        }
        return request.render("petty_cash.portal_cash_request_form", context)

    @http.route(
        ["/cash_request/submit"],
        type="http",
        auth="user",
        website=True,
        methods=["POST"],
    )
    def cash_request_submit(self, **kw):
        """Create new cash request"""
        uid = request.uid
        employee = (
            request.env["hr.employee"]
            .sudo()
            .search([("portal_user_id", "=", uid)], limit=1)
        )

        if not employee:
            return request.redirect("/my/cash_requests")

        # Collect per-line purpose and amount arrays from POST data
        post_data = request.httprequest.form
        purposes = post_data.getlist("line_purpose[]")
        amounts = post_data.getlist("line_amount[]")
        files = request.httprequest.files.getlist("line_attachment[]")

        # Build line_ids commands
        line_ids = []
        for idx, (purpose, amount) in enumerate(zip(purposes, amounts, strict=False)):
            purpose = purpose.strip()
            if not purpose:
                continue
            try:
                amt = float(amount)
            except (ValueError, TypeError):
                amt = 0.0
            line_vals = {"purpose": purpose, "amount": amt}
            if idx < len(files):
                file = files[idx]
                if file and file.filename:
                    line_vals["attachment"] = base64.b64encode(file.read())
                    line_vals["attachment_filename"] = file.filename
            line_ids.append((0, 0, line_vals))

        if not line_ids:
            return request.redirect("/cash_request/new")

        vals = {
            "employee_id": employee.id,
            "company_id": int(kw.get("company_id")),
            "currency_id": int(kw.get("currency_id")),
            "notes": kw.get("notes", ""),
            "date": kw.get("date") or fields.Date.today(),
            "vessel_id": int(kw.get("vessel_id")) if kw.get("vessel_id") else False,
            "line_ids": line_ids,
            "request_type": kw.get("request_type", "purchase"),
        }

        cash_request = request.env["petty.cash.request"].sudo().create(vals)

        # Handle file attachment
        if "attachment" in request.httprequest.files:
            file = request.httprequest.files.get("attachment")
            if file and file.filename:
                file_data = file.read()
                attachment = (
                    request.env["ir.attachment"]
                    .sudo()
                    .create(
                        {
                            "name": file.filename,
                            "datas": file_data,
                            "res_model": "petty.cash.request",
                            "res_id": cash_request.id,
                        }
                    )
                )
                cash_request.sudo().write({"attachment_ids": [(4, attachment.id)]})

        if kw.get("submit_now"):
            cash_request.action_submit()

        return request.redirect("/my/cash_request/%s" % cash_request.id)

    @http.route(
        ["/my/cash_request/<int:request_id>"], type="http", auth="user", website=True
    )
    def my_cash_request_detail(self, request_id, **kw):
        """Show cash request details"""
        cash_request = request.env["petty.cash.request"].sudo().browse(request_id)
        if not cash_request.exists():
            return request.not_found()

        # Check ownership
        uid = request.uid
        employee = (
            request.env["hr.employee"]
            .sudo()
            .search([("portal_user_id", "=", uid)], limit=1)
        )
        if not employee or cash_request.employee_id.id != employee.id:
            return request.not_found()

        return request.render(
            "petty_cash.portal_cash_request_detail",
            {
                "cash_request": cash_request,
            },
        )

    @http.route(
        ["/my/cash_request/<int:request_id>/submit"],
        type="http",
        auth="user",
        website=True,
        methods=["POST"],
    )
    def cash_request_submit_action(self, request_id, **kw):
        """Submit cash request for approval"""
        cash_request = request.env["petty.cash.request"].sudo().browse(request_id)
        if not cash_request.exists():
            return request.redirect("/my/cash_requests")

        # Check ownership
        uid = request.uid
        employee = (
            request.env["hr.employee"]
            .sudo()
            .search([("portal_user_id", "=", uid)], limit=1)
        )
        if (
            employee
            and cash_request.employee_id.id == employee.id
            and cash_request.state == "draft"
        ):
            cash_request.action_submit()

        return request.redirect("/my/cash_request/%s" % request_id)

    @http.route(
        ["/my/cash_request/<int:request_id>/cancel"],
        type="http",
        auth="user",
        website=True,
        methods=["POST"],
    )
    def cash_request_cancel_action(self, request_id, **kw):
        """Cancel cash request submission"""
        cash_request = request.env["petty.cash.request"].sudo().browse(request_id)
        if not cash_request.exists():
            return request.redirect("/my/cash_requests")

        # Check ownership
        uid = request.uid
        employee = (
            request.env["hr.employee"]
            .sudo()
            .search([("portal_user_id", "=", uid)], limit=1)
        )
        if (
            employee
            and cash_request.employee_id.id == employee.id
            and cash_request.state == "submitted"
        ):
            cash_request.action_draft()

        return request.redirect("/my/cash_request/%s" % request_id)


class PettyCashCustomerPortal(CustomerPortal):
    def _prepare_home_portal_values(self, counters):
        """Add cash request counter to portal home"""
        values = super()._prepare_home_portal_values(counters)
        if "cash_request_count" in counters:
            uid = request.uid
            employee = (
                request.env["hr.employee"]
                .sudo()
                .search([("portal_user_id", "=", uid)], limit=1)
            )
            if employee:
                values["cash_request_count"] = (
                    request.env["petty.cash.request"]
                    .sudo()
                    .search_count([("employee_id", "=", employee.id)])
                )
            else:
                values["cash_request_count"] = 0
        return values


class PettyCashPortalJSON(http.Controller):
    """JSON endpoints for AJAX requests"""

    @http.route(["/get_vessels_by_company"], type="json", auth="user", website=True)
    def get_vessels_by_company(self, company_id=None, **kw):
        """Returns cost centers filtered by company"""
        vessel_domain = [("plan_type", "=", "cost")]
        if company_id:
            vessel_domain.append(("company_id", "=", int(company_id)))

        vessel_records = (
            request.env["account.analytic.account"]
            .sudo()
            .search(
                vessel_domain,
                limit=500,
            )
        )

        vessels = [
            {
                "id": v.id,
                "name": v.complete_name or v.name,
            }
            for v in vessel_records
        ]

        return {"vessels": vessels}
