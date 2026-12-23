# Copyright 2026 XXP LLC
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models


class ResUsers(models.Model):
    _inherit = "res.users"

    def _create_user_from_template(self, values):
        """Create a portal user from the template and grant greeting points.

        Args:
            values (dict): Values used to copy the portal template user.

        Returns:
            res.users: The created user.
        """
        user = super()._create_user_from_template(values)
        if user.share and user.has_group("base.group_portal"):
            user.partner_id.sudo()._grant_loyalty_greeting_points()
        return user
