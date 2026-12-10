- Online store: the buyer chooses the payment method (`payment.method`) only
  at the last step of the checkout, so the restriction by payment mode does
  not apply there yet.
- Point of sale.
- A reward removed because the payment mode changed and that came from a
  promotional code or coupon is not applied again when the mode changes back:
  the code has to be entered again. Automatic promotions come back by themselves.
- Discount for early payment is not a promotion: it belongs to the payment
  term of Odoo core.
