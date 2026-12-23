# Copyright 2026 XXP LLC
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestLoyaltyPortalGreetingPoints(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["loyalty.program"].search([]).write({"active": False})
        cls.env["ir.config_parameter"].sudo().set_param(
            "auth_signup.invitation_scope", "b2c"
        )
        cls.greeting_amount = 50.0
        cls.order_point_amount = 1.0
        cls.product = cls.env["product.product"].create(
            {
                "name": "Greeting Product",
                "list_price": 100.0,
                "sale_ok": True,
                "taxes_id": [Command.clear()],
            }
        )
        cls.program = cls._create_loyalty_program(
            "Greeting Loyalty Program",
            greeting_amount=cls.greeting_amount,
            with_order_rule=True,
        )
        cls.greeting_rule = cls.program.rule_ids.filtered(
            lambda rule: rule.rule_trigger == "portal_registration"
        )

    @classmethod
    def _create_loyalty_program(
        cls, name, greeting_amount=50.0, with_order_rule=True, **kwargs
    ):
        """Create a loyalty program with optional greeting and order rules.

        Args:
            name (str): Program name.
            greeting_amount (float): Greeting points. Use 0 to skip the greeting rule.
            with_order_rule (bool): Whether to add a standard order rule.
            **kwargs: Extra program values.

        Returns:
            loyalty.program: Created program.
        """
        rule_commands = []
        if with_order_rule:
            rule_commands.append(
                Command.create(
                    {
                        "reward_point_mode": "order",
                        "reward_point_amount": cls.order_point_amount,
                        "minimum_qty": 1,
                    }
                )
            )
        if greeting_amount:
            rule_commands.append(
                Command.create(
                    {
                        "rule_trigger": "portal_registration",
                        "reward_point_amount": greeting_amount,
                    }
                )
            )
        values = {
            "name": name,
            "program_type": "loyalty",
            "trigger": "auto",
            "applies_on": "both",
            "rule_ids": rule_commands,
            "reward_ids": [
                Command.create(
                    {
                        "reward_type": "discount",
                        "discount": 5,
                        "discount_mode": "percent",
                        "discount_applicability": "order",
                        "required_points": 200,
                    }
                )
            ],
        }
        values.update(kwargs)
        return cls.env["loyalty.program"].create(values)

    def _signup_portal_user(self, login, name, token=None):
        """Create a portal user through the signup flow.

        Args:
            login (str): User login.
            name (str): User name.
            token (str): Optional signup token.

        Returns:
            res.users: Created portal user.
        """
        self.env["res.users"].signup(
            {"login": login, "name": name, "password": "portal-greeting"},
            token=token,
        )
        user = self.env["res.users"].search([("login", "=", login)], limit=1)
        self.assertTrue(user, "Signup must create a portal user.")
        return user

    def _get_partner_card(self, partner, program=None):
        """Return the loyalty card of a partner for a program.

        Args:
            partner (res.partner): Card owner.
            program (loyalty.program): Loyalty program.

        Returns:
            loyalty.card: Matching card or empty recordset.
        """
        program = program or self.program
        return self.env["loyalty.card"].search(
            [("partner_id", "=", partner.id), ("program_id", "=", program.id)]
        )

    def _create_sale_order(self, partner):
        """Create a draft sale order with one product line.

        Args:
            partner (res.partner): Order customer.

        Returns:
            sale.order: Draft order.
        """
        return self.env["sale.order"].create(
            {
                "partner_id": partner.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 1,
                        }
                    )
                ],
            }
        )

    def test_free_signup_creates_card_with_greeting_points(self):
        """
        Test that a free signup creates a card with greeting points.
        """
        user = self._signup_portal_user("free.greeting@example.com", "Free Greeting")
        card = self._get_partner_card(user.partner_id)
        self.assertEqual(
            card.partner_id,
            user.partner_id,
            "The signup card must belong to the portal partner.",
        )
        self.assertEqual(
            card.points,
            self.greeting_amount,
            "The card must receive the greeting amount.",
        )
        self.assertTrue(
            card.greeting_points_granted,
            "The card must record that greeting points were granted.",
        )

    def test_invited_partner_signup_grants_greeting_points(self):
        partner = self.env["res.partner"].create(
            {"name": "Invited Partner", "email": "invited.greeting@example.com"}
        )
        partner.signup_prepare()
        user = self._signup_portal_user(
            partner.email, partner.name, token=partner.signup_token
        )
        cards = self._get_partner_card(user.partner_id)
        self.assertEqual(len(cards), 1, "Invited signup must create one loyalty card.")
        self.assertEqual(
            cards.points,
            self.greeting_amount,
            "Invited signup must grant greeting points.",
        )

    def test_password_reset_does_not_grant_greeting_points(self):
        user = self._signup_portal_user("reset.greeting@example.com", "Reset Greeting")
        card = self._get_partner_card(user.partner_id)
        points_before = card.points
        user.partner_id.signup_prepare(signup_type="reset")
        self.env["res.users"].signup(
            {"password": "new-portal-greeting"},
            token=user.partner_id.signup_token,
        )
        self.assertEqual(
            card.points,
            points_before,
            "Password reset must not grant greeting points again.",
        )

    def test_internal_user_creation_does_not_grant_greeting_points(self):
        user = (
            self.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": "Internal Greeting",
                    "login": "internal.greeting@example.com",
                    "groups_id": [Command.set([self.env.ref("base.group_user").id])],
                }
            )
        )
        cards = self._get_partner_card(user.partner_id)
        self.assertFalse(
            cards, "Internal user creation must not create a loyalty card."
        )

    def test_second_grant_does_not_add_greeting_points_again(self):
        """
        Test that a second grant does not add greeting points again.
        """
        user = self._signup_portal_user("twice.greeting@example.com", "Twice Greeting")
        card = self._get_partner_card(user.partner_id)
        user.partner_id._grant_loyalty_greeting_points()
        self.assertEqual(
            card.points,
            self.greeting_amount,
            "A second grant must not add greeting points again.",
        )
        self.assertEqual(
            len(self._get_partner_card(user.partner_id)),
            1,
            "A second grant must not create a second card.",
        )

    def test_existing_card_receives_greeting_points_once(self):
        """
        Test that an existing card receives greeting points once.
        """
        partner = self.env["res.partner"].create(
            {"name": "Existing Card", "email": "existing.card@example.com"}
        )
        card = self.env["loyalty.card"].create(
            {
                "program_id": self.program.id,
                "partner_id": partner.id,
                "points": 10.0,
            }
        )
        partner.signup_prepare()
        self._signup_portal_user(
            partner.email, partner.name, token=partner.signup_token
        )
        cards = self._get_partner_card(partner)
        self.assertEqual(len(cards), 1, "Registration must reuse the existing card.")
        self.assertEqual(
            card.points,
            10.0 + self.greeting_amount,
            "Registration must add greeting points to the existing card.",
        )

    def test_greeting_rule_does_not_grant_points_on_sale_order(self):
        """
        Test that a greeting rule does not grant points on a sale order.
        """
        partner = self.env["res.partner"].create({"name": "Order Partner"})
        order = self._create_sale_order(partner)
        order._update_programs_and_rewards()
        greeting_points = self.greeting_amount
        order_points = sum(order.coupon_point_ids.mapped("points"))
        self.assertNotEqual(
            order_points,
            greeting_points,
            "A greeting rule must not grant greeting points on a sale order.",
        )
        self.assertEqual(
            order_points,
            self.order_point_amount,
            "The sale order must grant only the standard order rule points.",
        )

    def test_order_rule_still_grants_points_with_greeting_rule(self):
        """
        Test that the standard order rule still grants points with a greeting rule.
        """
        partner = self.env["res.partner"].create({"name": "Order Rule Partner"})
        order = self._create_sale_order(partner)
        order._update_programs_and_rewards()
        self.assertEqual(
            sum(order.coupon_point_ids.mapped("points")),
            self.order_point_amount,
            "The standard order rule must still grant order points.",
        )

    def test_first_order_adds_points_to_registration_card(self):
        """
        Test that the first order adds points to the registration card.
        """
        user = self._signup_portal_user("order.greeting@example.com", "Order Greeting")
        card = self._get_partner_card(user.partner_id)
        order = self._create_sale_order(user.partner_id)
        order._update_programs_and_rewards()
        order.action_confirm()
        card = self._get_partner_card(user.partner_id)
        self.assertEqual(
            card.partner_id,
            user.partner_id,
            "The first order card must belong to the portal partner.",
        )
        self.assertEqual(
            card.points,
            self.greeting_amount + self.order_point_amount,
            "The first order must add order points to the existing card.",
        )

    def test_inactive_expired_or_plain_program_grants_no_greeting(self):
        """
        Test that inactive, expired, or plain programs do not grant greeting points.
        """
        archived = self._create_loyalty_program("Archived Greeting")
        archived.active = False
        expired = self._create_loyalty_program("Expired Greeting", date_to="2000-01-01")
        plain = self._create_loyalty_program(
            "Plain Loyalty", greeting_amount=0, with_order_rule=True
        )
        self.program.active = False
        user = self._signup_portal_user("skip.greeting@example.com", "Skip Greeting")
        self.assertFalse(
            self._get_partner_card(user.partner_id, archived),
            "An archived program must not grant greeting points.",
        )
        self.assertFalse(
            self._get_partner_card(user.partner_id, expired),
            "An expired program must not grant greeting points.",
        )
        self.assertFalse(
            self._get_partner_card(user.partner_id, plain),
            "A program without a greeting rule must not create a card.",
        )

    def test_program_cannot_have_two_active_greeting_rules(self):
        """
        Test that a program cannot have two active greeting rules.
        """
        with self.assertRaises(ValidationError) as error:
            self.program.write(
                {
                    "rule_ids": [
                        Command.create(
                            {
                                "rule_trigger": "portal_registration",
                                "reward_point_amount": 10.0,
                            }
                        )
                    ]
                }
            )
        self.assertEqual(
            error.exception.args[0],
            "A loyalty program can have only one active portal registration rule.",
            "The error text must match the program constraint.",
        )

    def test_greeting_rule_rejected_on_non_loyalty_program(self):
        """
        Test that a greeting rule is rejected on a non-loyalty program.
        """
        with self.assertRaises(ValidationError) as error:
            self.env["loyalty.program"].create(
                {
                    "name": "Promo With Greeting",
                    "program_type": "promotion",
                    "trigger": "auto",
                    "applies_on": "current",
                    "rule_ids": [
                        Command.create(
                            {
                                "rule_trigger": "portal_registration",
                                "reward_point_amount": 10.0,
                            }
                        )
                    ],
                    "reward_ids": [
                        Command.create(
                            {
                                "reward_type": "discount",
                                "discount": 10,
                                "discount_mode": "percent",
                                "discount_applicability": "order",
                            }
                        )
                    ],
                }
            )
        self.assertEqual(
            error.exception.args[0],
            "A portal registration rule is allowed only on a Loyalty Cards program.",
            "The error text must match the loyalty program type constraint.",
        )

    def test_portal_wizard_grant_access_creates_card(self):
        """
        Test that when a portal wizard is used to grant access,
        a loyalty card is created with greeting points.
        """
        partner = self.env["res.partner"].create(
            {"name": "Wizard Partner", "email": "wizard.greeting@example.com"}
        )
        wizard = (
            self.env["portal.wizard"].with_context(active_ids=partner.ids).create({})
        )
        wizard.user_ids.action_grant_access()
        card = self._get_partner_card(partner)
        self.assertTrue(card, "Portal access grant must create a loyalty card.")
        self.assertEqual(
            card.points,
            self.greeting_amount,
            "Portal access grant must set greeting points.",
        )

    def test_create_greeting_rule_keeps_explicit_condition_values(self):
        """
        Test that when a greeting rule is created,
        the explicit condition values are kept.
        """
        program = self._create_loyalty_program(
            "Explicit Greeting Values", greeting_amount=0, with_order_rule=False
        )
        rule = self.env["loyalty.rule"].create(
            {
                "program_id": program.id,
                "rule_trigger": "portal_registration",
                "reward_point_amount": 10.0,
                "minimum_qty": 5,
                "minimum_amount": 20.0,
            }
        )
        self.assertEqual(
            rule.minimum_qty,
            5,
            "Create must keep the explicit minimum quantity.",
        )
        self.assertEqual(
            rule.minimum_amount,
            20.0,
            "Create must keep the explicit minimum amount.",
        )

    def test_create_greeting_rule_applies_defaults_for_missing_values(self):
        """
        Test that when a greeting rule is created,
        the default condition values are applied.
        """
        rule = self.greeting_rule
        self.assertEqual(
            rule.minimum_qty,
            0,
            "Create must apply the greeting default minimum quantity.",
        )
        self.assertEqual(
            rule.minimum_amount,
            0.0,
            "Create must apply the greeting default minimum amount.",
        )

    def test_write_greeting_rule_keeps_later_condition_values(self):
        """
        Test that when a greeting rule is written,
        the explicit condition values are kept.
        """
        rule = self.greeting_rule
        rule.write({"minimum_qty": 3, "minimum_amount": 15.0})
        self.assertEqual(
            rule.minimum_qty,
            3,
            "A later write must keep the new minimum quantity.",
        )
        self.assertEqual(
            rule.minimum_amount,
            15.0,
            "A later write must keep the new minimum amount.",
        )

    def test_write_switch_to_greeting_keeps_explicit_condition_values(self):
        """
        Test that when a greeting rule is switched to portal registration,
        the explicit condition values are kept.
        """
        program = self._create_loyalty_program(
            "Switch Greeting Trigger", greeting_amount=0, with_order_rule=True
        )
        rule = program.rule_ids[:1]
        rule.write(
            {
                "rule_trigger": "portal_registration",
                "minimum_qty": 4,
                "minimum_amount": 12.0,
            }
        )
        self.assertEqual(
            rule.rule_trigger,
            "portal_registration",
            "Write must set the portal registration trigger.",
        )
        self.assertEqual(
            rule.minimum_qty,
            4,
            "Switching the trigger must keep the explicit minimum quantity.",
        )
        self.assertEqual(
            rule.minimum_amount,
            12.0,
            "Switching the trigger must keep the explicit minimum amount.",
        )
