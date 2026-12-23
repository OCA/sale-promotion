# Copyright 2026 XXP LLC
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class LoyaltyRule(models.Model):
    _inherit = "loyalty.rule"

    rule_trigger = fields.Selection(
        selection=[
            ("order", "Sale order"),
            ("portal_registration", "Portal registration"),
        ],
        default="order",
        required=True,
        help="Sale order: standard rule that grants points on orders.\n"
        "Portal registration: grant greeting points when a portal partner registers.",
    )

    def _portal_registration_defaults(self):
        """Return values that disable order conditions on a greeting rule.

        Returns:
            dict: Field values that keep the greeting rule out of order matching.
        """
        return {
            "mode": "auto",
            "code": False,
            "minimum_qty": 0,
            "minimum_amount": 0,
            "product_domain": "[]",
            "product_ids": [(5, 0, 0)],
            "product_category_id": False,
            "product_tag_id": False,
            "reward_point_mode": "order",
        }

    @api.onchange("rule_trigger")
    def _onchange_rule_trigger(self):
        """Clear order conditions when the rule grants greeting points."""
        if self.rule_trigger == "portal_registration":
            self.update(self._portal_registration_defaults())

    @api.model_create_multi
    def create(self, vals_list):
        """Apply greeting-rule defaults on create and keep explicit values.

        Args:
            vals_list (list): List of value dicts used to create records.

        Returns:
            loyalty.rule: Created rules.
        """
        for vals in vals_list:
            if vals.get("rule_trigger") == "portal_registration":
                vals.update({**self._portal_registration_defaults(), **vals})
        return super().create(vals_list)

    def write(self, vals):
        """Apply greeting-rule defaults when the trigger becomes portal registration.

        Args:
            vals (dict): Values to write.

        Returns:
            bool: Result of the parent write.
        """
        if vals.get("rule_trigger") == "portal_registration":
            vals = {**self._portal_registration_defaults(), **vals}
        return super().write(vals)

    @api.constrains("rule_trigger", "program_id")
    def _check_portal_registration_program_type(self):
        """Allow greeting rules only on loyalty card programs."""
        for rule in self:
            if (
                rule.rule_trigger == "portal_registration"
                and rule.program_id.program_type != "loyalty"
            ):
                raise ValidationError(
                    _(
                        "A portal registration rule is allowed only on a "
                        "Loyalty Cards program."
                    )
                )

    @api.constrains("rule_trigger", "active", "program_id")
    def _check_unique_portal_registration_rule(self):
        """Allow at most one active greeting rule on a program."""
        for rule in self:
            if rule.rule_trigger != "portal_registration" or not rule.active:
                continue
            duplicates = rule.program_id.rule_ids.filtered(
                lambda other: other.rule_trigger == "portal_registration"
                and other.active
                and other != rule
            )
            if duplicates:
                raise ValidationError(
                    _(
                        "A loyalty program can have only one active portal "
                        "registration rule."
                    )
                )
