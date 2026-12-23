# Copyright 2026 XXP LLC
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class LoyaltyCard(models.Model):
    _inherit = "loyalty.card"

    greeting_points_granted = fields.Boolean(
        copy=False,
        help="Greeting points were already granted to this card at portal registration.",
    )
