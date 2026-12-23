# Copyright 2026 KMEE
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import Form, tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestSaleLoyaltyPaymentMode(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(
            context=dict(
                cls.env.context, tracking_disable=True, test_queue_job_no_delay=True
            )
        )
        method = cls.env.ref("account.account_payment_method_manual_in")
        PaymentMode = cls.env["account.payment.mode"]
        cls.mode_pix = PaymentMode.create(
            {
                "name": "Pix",
                "payment_method_id": method.id,
                "bank_account_link": "variable",
            }
        )
        cls.mode_boleto = PaymentMode.create(
            {
                "name": "Boleto",
                "payment_method_id": method.id,
                "bank_account_link": "variable",
            }
        )
        cls.mode_card = PaymentMode.create(
            {
                "name": "Card",
                "payment_method_id": method.id,
                "bank_account_link": "variable",
            }
        )
        cls.partner = cls.env["res.partner"].create({"name": "Partner"})
        cls.product = cls.env["product.product"].create(
            {"name": "Product", "list_price": 100}
        )
        # Demo programs would also reward the orders of these tests.
        cls.env["loyalty.program"].search([]).write({"active": False})
        cls.program = cls._create_program(
            "Open promotion", discount=10, applicability="cheapest"
        )
        cls.program_pix = cls._create_program(
            "Pix promotion", discount=5, modes=cls.mode_pix | cls.mode_boleto
        )

    @classmethod
    def _create_program(
        cls, name, discount, modes=None, applicability="order", **kwargs
    ):
        rule_vals = {
            "reward_point_mode": "order",
            "minimum_qty": 1,
            **kwargs.pop("rule", {}),
        }
        vals = {
            "name": name,
            "program_type": "promotion",
            "trigger": "auto",
            "applies_on": "current",
            "rule_ids": [Command.create(rule_vals)],
            "reward_ids": [
                Command.create(
                    {
                        "reward_type": "discount",
                        "required_points": 1,
                        "discount": discount,
                        "discount_mode": "percent",
                        "discount_applicability": applicability,
                    }
                )
            ],
            "payment_mode_ids": [Command.set(modes.ids)] if modes else [],
            **kwargs,
        }
        return cls.env["loyalty.program"].create(vals)

    def _create_order(self, mode=None):
        order = self.env["sale.order"].create(
            {
                "partner_id": self.partner.id,
                "payment_mode_id": mode.id if mode else False,
                "order_line": [
                    Command.create(
                        {"product_id": self.product.id, "product_uom_qty": 1}
                    )
                ],
            }
        )
        # The partner has no default payment mode, so the compute leaves it empty
        # unless the test sets one.
        order.payment_mode_id = mode
        return order

    def _rewarded_programs(self, order):
        return order.order_line.filtered("is_reward_line").reward_id.program_id

    def _apply_automatic(self, order):
        order._update_programs_and_rewards()
        # The seller applies the open promotions, as in the core flow.
        for coupon, rewards in order._get_claimable_rewards().items():
            if not coupon.program_id.payment_mode_ids:
                order._apply_program_reward(rewards, coupon)
        order._apply_payment_mode_rewards()

    def test_program_without_mode_applies_to_any_order(self):
        for mode in (self.mode_pix, self.mode_card, None):
            order = self._create_order(mode)
            self._apply_automatic(order)
            self.assertIn(self.program, self._rewarded_programs(order))

    def test_program_with_right_mode_applies(self):
        order = self._create_order(self.mode_pix)
        self._apply_automatic(order)
        self.assertIn(self.program_pix, self._rewarded_programs(order))
        order = self._create_order(self.mode_boleto)
        self._apply_automatic(order)
        self.assertIn(self.program_pix, self._rewarded_programs(order))

    def test_program_with_wrong_mode_does_not_apply(self):
        order = self._create_order(self.mode_card)
        self._apply_automatic(order)
        self.assertNotIn(self.program_pix, self._rewarded_programs(order))
        self.assertIn(self.program, self._rewarded_programs(order))

    def test_order_without_mode_gets_only_open_programs(self):
        order = self._create_order()
        self.assertFalse(order.payment_mode_id)
        self._apply_automatic(order)
        self.assertEqual(self._rewarded_programs(order), self.program)

    def test_mode_change_removes_and_applies_rewards(self):
        order = self._create_order(self.mode_card)
        self._apply_automatic(order)
        self.assertEqual(self._rewarded_programs(order), self.program)
        # Pix: the restricted promotion comes in, the open one stays.
        order.payment_mode_id = self.mode_pix
        self.assertEqual(
            self._rewarded_programs(order), self.program | self.program_pix
        )
        # Another allowed mode: nothing changes, nothing is applied twice.
        order.payment_mode_id = self.mode_boleto
        self.assertEqual(
            len(order.order_line.filtered("is_reward_line")),
            2,
        )
        # Back to a mode that is not allowed: the restricted promotion leaves.
        order.payment_mode_id = self.mode_card
        self.assertEqual(self._rewarded_programs(order), self.program)
        # No mode at all.
        order.payment_mode_id = False
        self.assertEqual(self._rewarded_programs(order), self.program)

    def test_mode_change_in_form(self):
        order = self._create_order(self.mode_card)
        self._apply_automatic(order)
        with Form(order) as form:
            form.payment_mode_id = self.mode_pix
        self.assertIn(self.program_pix, self._rewarded_programs(order))
        with Form(order) as form:
            form.payment_mode_id = self.mode_card
        self.assertNotIn(self.program_pix, self._rewarded_programs(order))

    def test_mode_change_discount_amount(self):
        order = self._create_order(self.mode_card)
        self._apply_automatic(order)
        self.assertAlmostEqual(order.amount_untaxed, 90.0)
        order.payment_mode_id = self.mode_pix
        # The Pix promotion adds its own discount on top of the open one.
        self.assertLess(order.amount_untaxed, 90.0)
        order.payment_mode_id = self.mode_card
        self.assertAlmostEqual(order.amount_untaxed, 90.0)

    def test_mode_change_ignored_when_not_quotation(self):
        order = self._create_order(self.mode_card)
        order.action_confirm()
        order.payment_mode_id = self.mode_pix
        self.assertNotIn(self.program_pix, self._rewarded_programs(order))

    def test_mode_change_on_order_without_lines(self):
        order = self.env["sale.order"].create({"partner_id": self.partner.id})
        order.payment_mode_id = self.mode_pix
        self.assertFalse(order.order_line)

    def test_refresh_can_be_skipped_by_context(self):
        order = self._create_order(self.mode_card)
        self._apply_automatic(order)
        order.with_context(skip_payment_mode_rewards_refresh=True).write(
            {"payment_mode_id": self.mode_pix.id}
        )
        self.assertNotIn(self.program_pix, self._rewarded_programs(order))

    def test_promotional_code(self):
        program = self._create_program(
            "Pix code",
            discount=20,
            modes=self.mode_pix,
            trigger="with_code",
            rule={"mode": "with_code", "code": "PIXCODE"},
        )
        order = self._create_order(self.mode_card)
        result = order._try_apply_code("PIXCODE")
        self.assertIn("error", result)
        self.assertFalse(order.code_enabled_rule_ids)
        order.payment_mode_id = self.mode_pix
        result = order._try_apply_code("PIXCODE")
        self.assertNotIn("error", result)
        coupon, rewards = next(iter(result.items()))
        order._apply_program_reward(rewards, coupon)
        self.assertIn(program, self._rewarded_programs(order))
        # The mode changes: the reward of the code leaves the order.
        order.payment_mode_id = self.mode_card
        self.assertNotIn(program, self._rewarded_programs(order))

    def test_promotional_code_without_restriction(self):
        self._create_program(
            "Open code",
            discount=20,
            applicability="cheapest",
            trigger="with_code",
            rule={"mode": "with_code", "code": "OPENCODE"},
        )
        order = self._create_order(self.mode_card)
        self.assertNotIn("error", order._try_apply_code("OPENCODE"))

    def test_unknown_code_keeps_core_answer(self):
        order = self._create_order(self.mode_pix)
        result = order._try_apply_code("NOSUCHCODE")
        self.assertTrue(result.get("not_found"))

    def test_coupon(self):
        program = self._create_program(
            "Next order coupons",
            discount=10,
            program_type="next_order_coupons",
            applies_on="future",
            rule={"reward_point_amount": 10},
        )
        first = self._create_order(self.mode_pix)
        first._update_programs_and_rewards()
        first.action_confirm()
        coupon = program.coupon_ids.filtered(lambda c: c.order_id == first)
        self.assertTrue(coupon)
        program.payment_mode_ids = self.mode_pix
        # Wrong mode: the coupon is refused.
        order = self._create_order(self.mode_card)
        result = order._try_apply_code(coupon.code)
        self.assertIn("error", result)
        self.assertFalse(order.applied_coupon_ids)
        # Right mode: the coupon is accepted and applied.
        order = self._create_order(self.mode_pix)
        result = order._try_apply_code(coupon.code)
        self.assertNotIn("error", result)
        rewards = result[coupon]
        order._apply_program_reward(rewards, coupon)
        self.assertIn(program, self._rewarded_programs(order))
        # The mode changes: the coupon reward leaves the order.
        order.payment_mode_id = self.mode_card
        self.assertNotIn(program, self._rewarded_programs(order))

    def test_is_payment_mode_allowed(self):
        self.assertTrue(self.program._is_payment_mode_allowed(self.mode_card))
        self.assertTrue(
            self.program._is_payment_mode_allowed(self.env["account.payment.mode"])
        )
        self.assertTrue(self.program_pix._is_payment_mode_allowed(self.mode_pix))
        self.assertFalse(self.program_pix._is_payment_mode_allowed(self.mode_card))
        self.assertFalse(
            self.program_pix._is_payment_mode_allowed(self.env["account.payment.mode"])
        )

    def test_mode_change_keeps_rewards_the_seller_removed(self):
        order = self._create_order(self.mode_card)
        self._apply_automatic(order)
        open_line = order.order_line.filtered(
            lambda line: line.is_reward_line
            and line.reward_id.program_id == self.program
        )
        self.assertTrue(open_line)
        # The seller removes the open promotion on purpose.
        open_line.unlink()
        self.assertNotIn(self.program, self._rewarded_programs(order))
        order.payment_mode_id = self.mode_pix
        # Only the restricted promotion is applied by the mode change.
        self.assertEqual(self._rewarded_programs(order), self.program_pix)

    def test_apply_payment_mode_rewards_skips_open_programs(self):
        order = self._create_order(self.mode_card)
        order._update_programs_and_rewards()
        order._apply_payment_mode_rewards()
        self.assertFalse(self._rewarded_programs(order))
        order.payment_mode_id = self.mode_pix
        order._update_programs_and_rewards()
        order._apply_payment_mode_rewards()
        self.assertEqual(self._rewarded_programs(order), self.program_pix)

    def _partner_with_mode(self, name, mode):
        partner = self.env["res.partner"].create({"name": name})
        partner.customer_payment_mode_id = mode
        return partner

    def test_mode_from_partner_refreshes_rewards(self):
        partner_pix = self._partner_with_mode("Pix partner", self.mode_pix)
        partner_card = self._partner_with_mode("Card partner", self.mode_card)
        order = self._create_order(self.mode_card)
        self._apply_automatic(order)
        self.assertNotIn(self.program_pix, self._rewarded_programs(order))
        # The compute of account_payment_sale picks the mode of the partner.
        order.partner_id = partner_pix
        self.assertEqual(order.payment_mode_id, self.mode_pix)
        self.assertIn(self.program_pix, self._rewarded_programs(order))
        order.partner_id = partner_card
        self.assertEqual(order.payment_mode_id, self.mode_card)
        self.assertNotIn(self.program_pix, self._rewarded_programs(order))

    def test_mode_from_partner_in_form(self):
        partner_pix = self._partner_with_mode("Pix partner", self.mode_pix)
        order = self._create_order(self.mode_card)
        self._apply_automatic(order)
        with Form(order) as form:
            form.partner_id = partner_pix
        self.assertEqual(order.payment_mode_id, self.mode_pix)
        self.assertIn(self.program_pix, self._rewarded_programs(order))

    def test_unrelated_write_does_not_refresh_rewards(self):
        order = self._create_order(self.mode_card)
        order.write({"partner_id": self.partner.id, "note": "x"})
        self.assertFalse(order.order_line.filtered("is_reward_line"))

    def test_payment_modes_of_another_company(self):
        other_company = self.env["res.company"].create({"name": "Other company"})
        other_mode = self.env["account.payment.mode"].create(
            {
                "name": "Other Pix",
                "company_id": other_company.id,
                "payment_method_id": self.mode_pix.payment_method_id.id,
                "bank_account_link": "variable",
            }
        )
        program = self.program_pix
        self.assertEqual(program.company_id, self.env.company)
        with self.assertRaises(ValidationError):
            program.payment_mode_ids = other_mode
        with self.assertRaises(ValidationError):
            program.write(
                {"payment_mode_ids": [(4, other_mode.id)]},
            )
        # Moving the program to another company with modes of this one fails too.
        with self.assertRaises(ValidationError):
            program.company_id = other_company
        # A program without company accepts the modes of any company.
        program.company_id = False
        program.payment_mode_ids = other_mode | self.mode_pix
        self.assertIn(other_mode, program.payment_mode_ids)

    def test_payment_mode_domain_uses_company_of_program(self):
        domain = self.env["loyalty.program"]._fields["payment_mode_ids"].domain
        self.assertIn("company_id", domain)
        self.assertIn("inbound", domain)
