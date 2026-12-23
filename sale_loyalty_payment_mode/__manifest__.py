# Copyright 2026 KMEE
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
{
    "name": "Sale Loyalty Payment Mode",
    "summary": "Restrict loyalty programs and promotions to payment modes",
    "version": "18.0.1.0.0",
    "category": "Sales/Sales",
    "author": "KMEE, Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/sale-promotion",
    "license": "AGPL-3",
    "development_status": "Beta",
    "maintainers": ["mileo"],
    "depends": ["sale_loyalty", "account_payment_sale"],
    "data": ["views/loyalty_program_views.xml"],
    "installable": True,
}
