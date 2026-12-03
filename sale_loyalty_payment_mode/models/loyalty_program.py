# Copyright 2026 KMEE
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class LoyaltyProgram(models.Model):
    _inherit = "loyalty.program"

    payment_mode_ids = fields.Many2many(
        comodel_name="account.payment.mode",
        string="Payment Modes",
        domain="[('payment_type', '=', 'inbound')] + "
        "([('company_id', '=', company_id)] if company_id else [])",
        help="Restrict the program to orders paid with one of these payment "
        "modes. Leave empty to make it available for any payment mode.",
    )

    @api.constrains("payment_mode_ids", "company_id")
    def _check_payment_mode_ids_company(self):
        for program in self.filtered("company_id"):
            wrong = program.payment_mode_ids.filtered(
                lambda mode, program=program: mode.company_id != program.company_id
            )
            if wrong:
                raise ValidationError(
                    _(
                        "The payment modes %(modes)s do not belong to the company "
                        "%(company)s of the program %(program)s.",
                        modes=", ".join(wrong.mapped("name")),
                        company=program.company_id.name,
                        program=program.name,
                    )
                )

    def _is_payment_mode_allowed(self, payment_mode):
        """Whether an order paid with payment_mode can use this program."""
        self.ensure_one()
        return not self.payment_mode_ids or payment_mode in self.payment_mode_ids
