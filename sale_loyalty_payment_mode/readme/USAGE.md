1. Create a quotation and choose its *Payment Mode*.
2. Automatic promotions that allow that payment mode are applied. Promotional
   codes and coupons of programs that do not allow it are refused with an
   error message.
3. When the *Payment Mode* of a quotation changes, the rewards that stopped
   being valid are removed and the automatic promotions restricted to payment
   modes that became valid are applied, with no need to click *Update
   Promotions*. The other programs follow the core flow and stay as the
   seller left them. This works for quotations (draft or sent) that already
   have order lines, and also when the mode changes because the customer or
   the company changed.
4. An order without payment mode only gets programs that have no payment mode
   restriction.

A quotation paid with a mode that the program allows gets the reward line.

![Quotation paid with a mode that gets the discount](../static/description/sale_order_with_reward.png)

Changing the payment mode of the quotation to one that the program does not
allow removes the reward line.

![Same quotation with another payment mode, without the reward line](../static/description/sale_order_without_reward.png)
