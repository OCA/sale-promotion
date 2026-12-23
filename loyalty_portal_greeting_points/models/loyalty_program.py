# Copyright 2026 XXP LLC
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class LoyaltyProgram(models.Model):
    _inherit = "loyalty.program"

    def _get_valid_products(self, products):
        """Exclude greeting rules from sale order product matching.

        Args:
            products (product.product): Products to match against program rules.

        Returns:
            dict: Mapping of loyalty.rule to matching products. Greeting rules
            map to an empty product set so they grant no order points.
        """
        rule_products = super()._get_valid_products(products)
        for rule in list(rule_products):
            if rule.rule_trigger == "portal_registration":
                rule_products[rule] = self.env["product.product"]
        return rule_products
