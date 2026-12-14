# Copyright 2021 Tecnativa - David Vidal
# Copyright 2023 Tecnativa - Stefan Ungureanu
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import Command, fields, models


class LoyaltyProgram(models.Model):
    _inherit = "loyalty.program"

    incompatible_promotion_ids = fields.Many2many(
        comodel_name="loyalty.program",
        relation="sale_loyalty_program_incompatibility_rel",
        column1="program_id",
        column2="incompatible_program_id",
        inverse="_inverse_incompatible_promotion_ids",
        string="Incompatible Promotions",
        domain="[('id', '!=', id), "
        "('program_type', 'not in', ['gift_card', 'ewallet'])]",
    )

    def _inverse_incompatible_promotion_ids(self):
        """We'll be ensuring that any program that could have been removed from the
        field will be compatible again and that any new program in the field will
        be incompatible with this one. So we will ensure that A ⊥ B as B ⊥ A

        Every counterpart is updated one by one with a link/unlink command. Reading
        or assigning the field over a multi-record set would operate on the union of
        all their incompatibilities and write that union back to each of them, which
        spreads unrelated programs across the whole group.

        The sync only has to run for the program that was written, so the recursive
        call triggered on each counterpart is skipped through the context.
        """
        if self.env.context.get("skip_incompatible_promotion_sync"):
            return
        for program in self:
            incompatible_programs = self.search(
                [
                    ("incompatible_promotion_ids", "in", program.ids),
                    ("id", "!=", program.id),
                ]
            )
            to_add_programs = program.incompatible_promotion_ids - incompatible_programs
            to_remove_programs = (
                incompatible_programs - program.incompatible_promotion_ids
            )
            for counterpart in to_add_programs:
                counterpart.with_context(
                    skip_incompatible_promotion_sync=True
                ).incompatible_promotion_ids = [Command.link(program.id)]
            for counterpart in to_remove_programs:
                counterpart.with_context(
                    skip_incompatible_promotion_sync=True
                ).incompatible_promotion_ids = [Command.unlink(program.id)]
