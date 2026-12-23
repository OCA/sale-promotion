# Copyright 2026 KMEE
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import _, models
from odoo.osv import expression

PAYMENT_MODE_TRIGGER_FIELDS = {"payment_mode_id", "partner_id", "company_id"}


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def _filter_programs_by_payment_mode(self, programs):
        self.ensure_one()
        return programs.filtered(
            lambda program: program._is_payment_mode_allowed(self.payment_mode_id)
        )

    def _get_program_domain(self):
        """Programs with payment modes only match orders paid with one of them.

        The core uses this domain to search the automatic programs, to check the
        applied coupons and to drop the rewards of programs that stopped
        matching, so one restriction covers promotions, codes and coupons.
        """
        domain = super()._get_program_domain()
        return expression.AND(
            [
                domain,
                [
                    "|",
                    ("payment_mode_ids", "=", False),
                    ("payment_mode_ids", "in", self.payment_mode_id.ids),
                ],
            ]
        )

    def _try_apply_code(self, code):
        self.ensure_one()
        domain = expression.AND(
            [
                self._get_trigger_domain(),
                [("mode", "=", "with_code"), ("code", "=", code)],
            ]
        )
        program = self.env["loyalty.rule"].search(domain).program_id
        if not program:
            program = self.env["loyalty.card"].search([("code", "=", code)]).program_id
        if program and not self._filter_programs_by_payment_mode(program):
            return {"error": _("This code is not valid for this payment mode.")}
        return super()._try_apply_code(code)

    def write(self, vals):
        """Refresh the rewards when the payment mode of a quotation changes.

        The mode changes by an explicit write, but also when the partner or the
        company change and the compute of account_payment_sale picks the mode
        of the partner, so the mode is compared before and after the write.
        """
        if not self.env.context.get(
            "skip_payment_mode_rewards_refresh"
        ) and PAYMENT_MODE_TRIGGER_FIELDS.intersection(vals):
            before = {order.id: order.payment_mode_id for order in self}
            res = super().write(vals)
            self.filtered(
                lambda order: order.state in ("draft", "sent")
                and order.payment_mode_id != before[order.id]
            )._refresh_rewards_for_payment_mode()
            return res
        return super().write(vals)

    def _refresh_rewards_for_payment_mode(self):
        """Drop the rewards that stopped being valid and apply the new ones.

        Same recomputation the "Update Promotions" button does, plus the
        automatic application of the rewards that became claimable. Only the
        programs restricted to payment modes are applied automatically, the
        others follow the core flow and stay as the seller left them.
        """
        for order in self.with_context(
            skip_payment_mode_rewards_refresh=True, skip_auto_refresh_coupons=True
        ):
            if not order.order_line:
                continue
            order._update_programs_and_rewards()
            order._apply_payment_mode_rewards()

    def _apply_payment_mode_rewards(self):
        self.ensure_one()
        claimable = self._get_claimable_rewards()
        applied_rewards = self.order_line.reward_id
        changed = False
        for coupon, rewards in claimable.items():
            if (
                not coupon.program_id.payment_mode_ids
                or coupon.program_id.trigger != "auto"
                or len(rewards) != 1
                or (rewards.reward_type == "product" and rewards.multi_product)
                or rewards in applied_rewards
            ):
                continue
            result = self._apply_program_reward(rewards, coupon)
            changed = changed or not (result and "error" in result)
        if changed:
            self._update_programs_and_rewards()
