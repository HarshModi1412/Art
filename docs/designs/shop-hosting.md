# Shops on the internet

Approved by the owner on 23 Dec 2026 ("Yes, build it"). The website is not coming back, so
each seller's shop is served by Cloudflare, with its data in the Supabase project the app
already uses. Orders land in the seller's app.

## The parts

| Part | Where | Job |
|---|---|---|
| Shop site | `OneTapManager/shop-site` (a Cloudflare Worker) | Serves shop pages and pictures, passes shoppers' actions on |
| Public shop functions | `OneTapManager/supabase/functions/phone/shop.ts` | Prices carts, takes orders, payments, logins, reviews |
| Seller's side | `.../phone/publish.ts` | Stores the shop's pages, hands waiting orders to the phone |
| On the phone | `OneTapManager/app/src/main/python/phone_shop.py` | Renders the shop and sends it, brings orders in |
| Table and bucket | `Art/supabase/shop.sql` | `shop_records`, public bucket `shops` |

## Rules it is built on

1. **Only the phone writes the seller's account.** An account is one `user_state` row, saved
   whole. If the public side wrote an order into it, the phone's next save would erase the
   order. Shoppers' actions go into `shop_records` instead, and the phone collects them.
2. **`shop_records` is only added to.** A new version of a customer or review is a new row, so
   deleting a collected row can never lose something written since. Sign-ins (`session`) and
   Razorpay payments (`intent`) belong to the public side and are never collected.
3. **The page is what the app renders.** The phone runs the same Python that draws the shop and
   sends the finished files. Nothing about how a shop looks is written twice.
4. **Prices come from the server.** With the pages the phone sends a price list (`book`) that
   shoppers cannot see. Carts and orders are priced from it, never from the browser.
5. **Stock is counted safely.** What a shopper may buy is the book's stock minus orders still
   waiting. The phone sends the lower stock before it clears the waiting orders, so a mistake
   can only show too little stock, never too much. After saving an order the function looks
   again, and the later of two orders for the last piece is undone. The trigger in
   `supabase/shop.sql` saves a shop's orders one at a time; without it, orders in the same
   instant cannot see each other and too many are accepted (it happened on the real project,
   and a stand-in database that answers one request at a time never shows it).
   The phone writes down how far it got after every step, so losing the signal halfway never
   takes stock twice or not at all.
6. **The shop address is not in the app.** It is the `shop_address` row in `app_config`. Until
   it is set the app says the shop is not on the internet yet.

## Safety

- All shops share one web address, so shop pages may only run the site's own scripts, plus
  Razorpay's. A seller cannot add a script that reads another shop's sign-ins.
- Guests see only the orders placed in that browser. On the old website, ordering with
  someone's phone number showed that person's earlier orders.
- Claiming a guest's past orders by registering needs the phone number they ordered with.
- Wrong passwords, orders, sign-ups and codes are limited per shop and per visitor. The
  visitor's address comes from the Worker and can be faked by someone who skips it, so every
  limit that matters is also counted per shop or per account.
- The Worker holds no secret.

## Not in this build

- A seller's own domain (such as korastudio.com). The app does not offer it.
- Password emails to shoppers. The shop answers as the website does without email set up.
- Google Analytics on shop pages.
