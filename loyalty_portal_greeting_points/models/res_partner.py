# Copyright 2026 XXP LLC
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import datetime

from odoo import models


class ResPartner(models.Model):
    _inherit = "res.partner"

    def _get_portal_greeting_programs(self):
        """Find loyalty programs that grant greeting points.

        Returns:
            loyalty.program: Active loyalty programs with a greeting rule that
            match the current company and validity date.
        """
        self.ensure_one()
        return (
            self.env["loyalty.program"]
            .sudo()
            .search(
                [
                    ("active", "=", True),
                    ("program_type", "=", "loyalty"),
                    ("sale_ok", "=", True),
                    ("rule_ids.rule_trigger", "=", "portal_registration"),
                    ("rule_ids.active", "=", True),
                    "|",
                    ("company_id", "=", False),
                    ("company_id", "=", self.env.company.id),
                    "|",
                    ("date_to", "=", False),
                    ("date_to", ">=", datetime.date.today()),
                ]
            )
        )

    def _grant_loyalty_greeting_points(self):
        """Create or update loyalty cards with greeting points.

        For each matching program, create one nominative card and add the greeting amount
        to it, or add the greeting amount once to an existing card if the card already exists.
        """
        loyalty_card_obj = self.env["loyalty.card"].sudo()
        for partner in self:
            for program in partner._get_portal_greeting_programs():
                rule = program.rule_ids.filtered(
                    lambda rule: rule.active
                    and rule.rule_trigger == "portal_registration"
                )[:1]
                if not rule:
                    continue
                card = loyalty_card_obj.search(
                    [
                        ("partner_id", "=", partner.id),
                        ("program_id", "=", program.id),
                    ],
                    limit=1,
                )
                if card.greeting_points_granted:
                    continue
                if card:
                    card.write(
                        {
                            "points": card.points + rule.reward_point_amount,
                            "greeting_points_granted": True,
                        }
                    )
                else:
                    loyalty_card_obj.with_context(
                        loyalty_no_mail=True, tracking_disable=True
                    ).create(
                        {
                            "program_id": program.id,
                            "partner_id": partner.id,
                            "points": rule.reward_point_amount,
                            "greeting_points_granted": True,
                        }
                    )
