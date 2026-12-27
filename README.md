# One Tap Manager

**Connect what you already sell on. Get told what to fix.**

An operations tool for small Indian sellers — clothing, jewellery, perfume.
It reads the sales they already make (marketplace exports, POS files, their own
storefront) and answers the one question a seller opens a dashboard with: *what
should I do this morning?* Restock these four. Win back these twelve. Fix this
complaint theme. Then it does most of it for them.

FastAPI + vanilla-JS SPA. No Streamlit dependency anywhere.

Internal identifiers (`cx_*` storage keys, `CAFEX_DATA_DIR`, folder names) still
carry the old CafeX name on purpose — renaming them would break every existing
login, saved dataset and deployment.

## Architecture

```
backend/
  main.py            FastAPI app — all REST endpoints + serves the frontend
  core/
    auth.py          Login (user.csv) + rate limiting (usage_logs.csv, 5 uses / 5h)
    mapper.py        Column mapping: suggest -> user confirms -> Transactions df
    analytics.py     Sales analytics, subcategory trends, RFM segmentation
    ai.py            GPT Business Analyst (BA.py) + Chatbot (chatbot2.py) ports
  static/
    index.html       Single-page app (Instructions/Mapping/Analytics/SubCategory/RFM/Analyst AI/Chatbot)
    app.js           Routing, upload, Plotly.js rendering, auth, chat
    styles.css       Original dark-navy identity, rebuilt as a design system
data/
  user.csv           email,password  (demo@cafex.com / demo123 included)
  usage_logs.csv     created automatically
```

## What changed from Streamlit

| Streamlit | Web app |
|---|---|
| `st.session_state` | Browser session id header + login bearer token; data held server-side per session |
| `st.file_uploader` | `POST /api/upload` with drag-and-drop UI |
| Sidebar radio pages + `st.rerun()` | Client-side SPA router — no full-page reruns |
| `st.secrets["OPENAI_API_KEY"]` | `OPENAI_API_KEY` environment variable |
| `st.plotly_chart(fig)` | Backend returns JSON chart data; Plotly.js renders it |
| `@st.cache_data` on LLM calls | `functools.lru_cache` keyed on the same prompt/df-hash |

All business logic is preserved: same login flow, same 5-per-5-hour rate limits,
same GPT models (`gpt-4.1-mini`), same prompts, same JSON-extraction and chart-spec
logic from BA.py, same first-message "3 profit tips" behavior and "X vs Y"
auto-chart detection from chatbot2.py.

## Website Builder (each seller gets one storefront)

A seller builds their own selling website from the **Website Builder** app in
Smart mode, and every order it takes flows back into the same analytics that
uploads and marketplace connectors feed.

```
backend/core/
  sitebuilder.py   6 designs + 8 older themes, fonts, the site document, handle index
  storefront.py    shopper accounts, cart pricing, orders, the sales mirror
Smart CafeX/storefront/
  store.html/.css/.js   the public shop — one page app, theme-driven
  designs.js/.css       the six designs that draw their own home page
supabase/site.sql       migration (additive; safe to re-run)
```

**Designs.** Six, each with its own page layout, made for a kind of shop: Runway
(clothing), Jharokha (jewellery), Label (perfume and beauty), Bazaar (ethnic wear,
gifts, snacks), Daily (food, big ranges) and Rooms (home, handmade). The palettes
and fonts are `sitebuilder.DESIGNS`; the layouts are `storefront/designs.js` and
their looks `storefront/designs.css`; the picker's pictures are in
`storefront/previews/`. A new shop opens in the design made for its products
(`_FIRST_DESIGN`). Each product appears once on a home page, and every section the
seller can switch on is drawn: `scripts/test_storefront_render.js` checks both.

**Older themes.** Eight more share one page layout and stay for shops already on them — Studio,
Maison, Charge, Atelier, Lustre, Counter, Bloom and Obsidian — with their own
layout, type scale, palette and motion: fade-up reveals, headline word-rise,
mask reveals, vertical parallax, horizontal collection rails, pinned sections,
a scrolling claims band, image zoom, a shine sweep and drifting gradients.
Icons are a shared stroke set (`sitebuilder.ICONS`) rendered identically in the
storefront and the builder — no emoji anywhere.

**The editor.** Step three of the builder is the live site on the left and an
inspector on the right. Click a photo, a headline, the promise strip or the
footer on the site and the matching controls open beside it; change a control
and the canvas repaints in place — no reload, nothing saved until you say so.
The bridge is `postMessage` in both directions, and the canvas repaints from
`POST /api/site/resolve`, the same resolver the published site uses, so the
preview can never drift from the real thing. Entering this step saves the draft
once, silently, so the canvas always has an address to load — a seller never has
to publish just to see their own site.

**Motion.** A brand curtain with a counter on first visit (once per session, and
never in the editor), a hairline down the left edge that fills as you read, a
spotlight product whose photo sticks while its copy scrolls past, figures that
count themselves up, a statement that brightens word by word tied to scroll
position, a scarcity bar that reads real stock, product cards that play their
clip on hover, and buttons that lean towards the cursor. All of it is opt-in per
theme and collapses cleanly under `prefers-reduced-motion` or the seller's
"Animation: none".

**Media.** One upload endpoint takes stills *and* video — hero clips, lookbook
clips and a per-product clip that plays on card hover (48MB for video, 10MB for
images). The builder nudges for the ones that matter most rather than leaving
empty slots unexplained.

**Type.** Three roles, each with its own family and a live preview: display,
body, and the small uppercase face on eyebrows, buttons and prices. Display size,
weight and letter-spacing plus body size are sliders on top. Every fixed label on
the page — section eyebrows and headings, the newsletter copy, the shop page
title — is editable text, not a string in the source.

**Layout.** The page width tracks the viewport (`min(1660px, 92vw)`, or edge to
edge) instead of stranding a fixed column on a wide monitor, with a real mobile
pass: a full-screen nav drawer, collapsed grids and rails, and stacked product
and checkout pages.

**Products.** The storefront sells the Product Management catalogue — the same
records, extended with a photo, gallery, description, key points, MRP and stock.
Every product carries a **List on my website** switch, on by default.

**Shoppers.** Accounts are per store: a shopper who signs up on one seller's site
is that seller's customer and nobody else's, and they appear in that seller's RFM
and Win-Back modules. A shopper must be signed in to place an order.

**Money.** The cart is priced server-side at checkout — flat shipping with a
free-shipping threshold, GST inclusive or added, optional minimum order, cash on
delivery. Orders deduct product stock and, where a product is linked to inventory
in Supply Management, the materials behind it.

**Orders.** The separate **Orders** app lists every order with its customer,
address and items, moves it through New → Confirmed → Packed → Shipped →
Delivered (or Cancelled, which returns the stock), and exports CSV.

**Listed Platforms.** The home screen opens with one strip for every place the
seller sells: their own site, Shopify and Amazon (live connectors), and Flipkart
and Myntra marked *Yet to come*. The switch on each live channel decides whether
its sales count in analytics — turning the site off removes its rows and turning
it back on restores them, with no double-counting either way.

Run `python scripts/test_website_builder.py` to exercise the whole loop against a
throwaway data directory, and `node scripts/test_storefront_render.js` to render
the storefront's own views (signed in, and as a guest) with a minimal DOM — the
guest-checkout crash was in the browser bundle, where no server-side test could
have seen it.

## Site structure

- `/` — marketing landing page (MSME positioning, multilingual sample-story wall, pricing)
- `/s/<handle>` — a seller's own storefront (Website Builder)
- `www.theirshop.com` — the same storefront on the seller's own domain
- `/smart` — the workspace (`/app`, the retired Classic interface, redirects here)

## Their own domain

A shop at `/s/kora-studio` reads as somebody's sub-page. The same shop at
`korastudio.com` is a business, and it is the address that goes on a card, a
label and a bio.

The seller types the domain they bought into step one of the builder.
`sitebuilder.normalise_domain()` strips the `https://`, the trailing slash and
the path people paste, refuses an IP or a bare word, and `claim_domain()` writes
it to a global index — one domain, one shop, checked before it is saved, so two
accounts cannot claim the same name. The bare domain and its `www` twin are
registered together and both resolve.

Serving it is a Host-header middleware in `main.py`: a request whose Host is not
the app's own looks the domain up, and a hit renders that storefront at `/`
(paths the app owns — `/api`, `/app`, `/static`, `/s` — are excluded first).
`window.__STORE_HANDLE__` is injected into the page, so `store.js` knows which
shop it is without a handle in the URL.

The builder shows the two DNS records to add (CNAME on `www`, ALIAS/ANAME on the
bare domain) and a **Check it** button that says what is actually wrong:
not resolving yet, resolving somewhere else, or resolving here but not accepted
by the host. On Render the last step is Settings → Custom Domains; DNS being
correct while the host has never heard of the domain is the failure that wastes
an afternoon, so it is named.

## Pricing model — two ways to pay, offered side by side

Everything is controlled by `backend/core/pricing.py` + the `LAUNCH_MODE` env var.

**While `LAUNCH_MODE=true` (default): nothing is gated.** Every account behaves
as Pro and the UI labels paid rows "Free during launch". The permanent free tier
is already written down, so flipping `LAUNCH_MODE=false` later is a non-event
rather than a surprise bill.

### 1. Subscription — three tiers, flat monthly, per outlet

| Tier | Price | What it adds |
|---|---|---|
| **Free** | ₹0 forever | Sales analytics, category + sub-category trends, RFM segments, the at-risk list, **your own selling website + orders** (with our footer line), 25 products, 5 AI uses/day |
| **Semi Pro** | ₹499 / month | Unlimited win-back campaigns, complaint analysis, positioning reports, the morning digest, 250 products, footer line removed, 50 AI uses/day |
| **Pro** | ₹999 / month | Supply Management (ROP, EOQ, safety stock, waste), PDF purchase orders, Position Strategy, unlimited AI/products/outlets, custom domain |

Gating lives in `FEATURE_MIN_PLAN`. Legacy `pro` / `chain` rows in `user.csv`
normalise to the Pro tier, so no existing account loses access.

### 2. Usage — credits that never expire

For sellers who work in bursts. `CREDIT_PACKS`: ₹299 / 100, ₹749 / 300,
₹1,999 / 1000. `CREDIT_COST` prices the heavy actions — a win-back campaign is
10, a positioning report 15, a complaint analysis 12, one AI run 1. Analytics,
the storefront and Orders stay free on either path.

Deliberately **not** priced per order and never a percentage of sales: that is
the tax sellers already pay their app stack, and the thing they complain about
loudest.

### What it replaces

`pricing.stack_comparison()` is the honest comparison the pricing page renders:
analytics ₹1,600 + inventory ₹2,500 + win-back ₹1,500 + reviews ₹1,200 + order
management ₹800 ≈ **₹7,600/month across four to six separate apps**, against
₹999 for Pro.

Gated endpoints return **HTTP 402** with a body from `billing.paywall()` that
names *both* routes past it — the tier that includes the feature, and what it
costs in credits — so a seller is never told a subscription is the only option.

## Payments (Razorpay)

1. Create an account at dashboard.razorpay.com -> Settings -> API Keys (start with **test mode** keys `rzp_test_...`)
2. Set `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET` env vars alongside `OPENAI_API_KEY`
3. `pip install razorpay`
4. Any "Buy" button in the in-app pricing modal -> `POST /api/pay/create-order {product}` ->
   Razorpay checkout opens -> on success the backend verifies the HMAC signature and
   records the purchase (or activates Chain). Test card: 4111 1111 1111 1111, any future expiry/CVV.
5. Switch to live keys + complete Razorpay KYC before charging real money.

Note: `chain_monthly` is a monthly-price checkout as a one-time payment. For
auto-recurring billing use Razorpay Subscriptions (create a Plan in the dashboard
and swap order.create for subscription.create).

## Today, and the morning digest

`backend/core/today.py` builds one ranked list of what needs the seller now —
new orders, items below their reorder point, customers slipping away, a rising
complaint theme, an unpublished site, unlinked platform names. Every item names
a module and a route, so each row is one click from the doing.

Two surfaces render that same list, which is why they can never disagree:

* the **Today** strip above the home tiles (`GET /api/today`)
* the **morning digest** (`POST /api/digest`, `/api/digest/test`, `/api/digest/run`)

Delivery goes through `backend/core/messaging.py`: **email works now** (set
`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`; add
`SMTP_TLS=false` for a plain relay), and **WhatsApp is stubbed behind
`WHATSAPP_ENABLED`** — every message already carries a WhatsApp-shaped variant,
so connecting a BSP is one function (`_send_whatsapp`) and no caller changes.
With no SMTP configured, sends land in an in-memory outbox readable at
`GET /api/dev/outbox`, so password reset is testable on a fresh deploy.

Point a cron at `POST /api/digest/run` hourly; it sends only the sellers whose
chosen hour is now.

## Where uploaded media is saved

`backend/core/media.py`. Logos, hero art, hero clips, story stills, lookbook
clips and product photos.

**The bug this replaced.** Uploads were written to
`backend/../data/generated_images/` — a folder inside the checked-out
repository. Render rebuilds that from git on every deploy, so every image and
video a seller had ever uploaded was deleted on the next restart, while their
site document kept pointing at `/generated_images/<name>` and showed broken
slots. Re-uploading never fixed it, because the next deploy wiped those too.

**Where files go now**, in order of durability:

1. **Supabase Storage** — `SUPABASE_BUCKET` (default `user-datasets`) under a
   `media/` prefix. Survives redeploys, restarts and changing host. The bucket
   can stay private: bytes are served through the app, never by a public link.
2. **A local cache** under `CAFEX_DATA_DIR` (a mounted Render disk when one is
   attached, otherwise a temp dir), re-filled from Storage on a miss. Losing
   the cache costs a round-trip, never data.

The URL never changed — still `/generated_images/<filename>` — so every site
document and product row already saved keeps working. A file still sitting in
the old repo folder is served from there **and copied up to Storage as it is
read**, so the estate heals itself; `POST /api/media/backfill` does the whole
folder in one go.

`GET /api/media/status` reports whether uploads are actually durable on this
deployment, and the app shows a warning above every upload control when they
are not — rather than letting a seller find out from their own storefront.

Run `supabase/variants.sql` once: it adds the `video_url`, `options` and
`variants` columns plus a `media` index table.

## Payments on seller storefronts

`backend/core/store_payments.py`. **Each seller connects their own Razorpay
account** — money moves from the shopper straight into the seller's bank. We
never hold it, which keeps this out of payment-aggregator territory (collecting
on someone else's behalf and settling later means RBI licensing, KYC and a
settlement ledger).

Credentials live in `secrets_store` (Fernet-encrypted, same vault as the
marketplace connectors). The secret is write-only: the settings screen only ever
learns that a key exists and its last four characters.

**Partial COD.** A store can require a flat advance paid online, with the balance
in cash on delivery — the seller sets the rupee amount in the Checkout step.
This is the cheapest lever a small Indian seller has: Shipway's FY25 data puts
return-to-origin at 26% on COD against under 2% prepaid. `split_due()` is the
one place that decides what is owed now versus later, and it is recomputed
server-side at order time from the app's own prices, never from anything the
browser sent. An order with an unpaid advance is refused.

The signature is verified against the seller's own secret before any order is
created, so a forged callback cannot produce an order.

Run `pip install razorpay` (already in requirements.txt).

## Product Studio

`backend/core/studio.py`. The Content Creator generates a post from a topic and
a product *type*, which produces a stock-looking picture of "a perfume" rather
than of *their* perfume. Studio starts from what the seller actually has.

* **A brand profile, once per account** — what they make and why, who buys it,
  the look, the voice, the palette, what to never say. This is what keeps twenty
  generated posts feeling like one brand.
* **Per-product material** — photos, clips, the story, the materials, what makes
  it different, who it's for. `completeness()` scores it and names the single
  missing piece worth adding next, with the reason ("one photo makes one post;
  three makes a week of them") rather than an unexplained empty box.
* **`build_brief()`** assembles brand + product into one brief, so the caption
  and the image are generated against the same instructions. `image_prompt()`
  carries the brand's look, palette and refusals; `caption_prompt()` carries its
  voice.
* **Post angles** are derived from the material actually supplied — writing a
  story unlocks a story angle — so a seller can see why each was suggested.

Generated images are always flagged `image_is_generated` and labelled in the UI.
A seller should always know which of their pictures is a photograph of a real
object. Without an OpenAI key, captions fall back to a written template and
image generation is off — Studio is never a dead screen.

## Win-back campaigns that actually send

`backend/core/campaigns.py`. The app used to produce a list and an Excel file
and stop. Now it sends: **email over SMTP today**, and WhatsApp through a
provider the moment one is connected. Until then every recipient with a phone
number comes back as a **click-to-chat link** (`wa.me/<number>?text=…`) that
opens WhatsApp with the message already written — which genuinely works for a
seller with forty at-risk customers, and means the feature is honest on day one.

Sending records the campaign in `winback_proof` automatically, so "did you send
it" stops being something the seller has to remember to tick. A customer with
neither an email nor a phone is reported as skipped, not silently dropped.

## Inventory and Suppliers, split

They were one module, which meant changing a supplier's phone number required
opening every item they stock.

* **Inventory Management** — what you hold, what each sold product uses up
  (the recipe links), and waste.
* **Suppliers & Purchase Orders** — who you buy from, when to reorder, the PO PDF.

`supply.get_suppliers()` derives the supplier list from the items they stock and
`upsert_supplier()` writes an edit back across all of them, so there is one place
to change a phone number and no migration was needed. `detach_supplier()` returns
the item ids it cleared so the undo can put them back — once the last item is
cleared there is no supplier left to look up by name. Removing a supplier never
removes stock.

## Automatic replenishment (DOS → PO → supplier)

Every raw material is judged on **days of supply**:

    DOS = current stock ÷ average daily consumption

Consumption comes from product sales (website orders included, or the past
sales uploaded under Suppliers) over the last 30 days, converted to raw
material through the recipe links (`qty_per_unit` in *What each product
uses*). Each item stores its supplier's **lead time**.

**The trigger.** Every order placed (`storefront.place_order` →
`replenish.after_order`) re-checks the materials that order used; *Check stock
now* re-checks everything. The rule is `DOS ≥ 1.2 × lead time`. If it holds,
nothing happens. If not, a **draft PO** is made for that material at its DOQ,
grouped one PO per supplier; an item already on a draft/open/sent/shipped PO
is never ordered twice.

**DOQ (default order quantity)**, per item, saved in `supply_doq_table`:

1. the seller's own DOQ, if typed in the table — always wins;
2. else, once ordering cost (S) and holding cost (H) are entered **and** there
   is at least a month of sales: annual demand D = monthly consumption × 12,
   `EOQ = √(2DS/H)`; DOQ = EOQ if EOQ > MOQ, otherwise MOQ;
3. else the supplier's MOQ;
4. with no MOQ either, enough to cover 1.2 × lead time.

**Approval panel.** Each draft PO is a card with *Approve*, *Details* and
*Cancel*. Details shows every line with its DOS, lead time and editable
quantity, plus the email the content writer drafted (editable, *Rewrite with
AI*). Approve renders the PO PDF (`po_pdf.py`, supplier copy) and emails it as an
attachment to the address saved in the Supplier module — **from the seller's own
mailbox** once they connect it (`seller_mail.py`), otherwise from the server's
SMTP account with Reply-To set to the seller. With neither, the PO is marked
approved and the seller gets the PDF plus a ready-filled `mailto:` to send it
themselves.

Behaviour changes worth knowing: "below reorder" now means the DOS rule above
(the old safety-stock field is gone from the form), and approving the reorder
insight drafts POs through this same path instead of making order sheets.

## Forms are step-by-step

*Add item* lives only in Inventory Management. It is a three-step form
(item → supplier → how much to order), with Next/Back and the submit button on
the last step only; the product is picked from Product Management and its name
can then be edited. *Add product* is the same shape in four steps (basics → photos &
copy → sizes & stock → on my site).

## Storefront sections

Featured, Spotlight and the product grid all used to slice the top of the same
list, so a ten-product catalogue looked like it was repeating itself down the
page. Products now carry `featured` and `spotlight` flags, set per product in
Product Management. If the seller has picked none, the site falls back to
automatic — and the spotlight avoids whatever the featured rail is already
showing, so the two blocks can never show the same thing.

## Where this product sits

Shopify has the right customer and sells the thinking as apps. Odoo has the
right depth and is built for a business with an implementation partner. This is
Shopify's customer served to Odoo's standard: one connected data model, entered
through a front door a jewellery seller with 40 SKUs can actually get through.

We do not have manufacturing, multi-warehouse, payroll or double-entry
accounting, and the landing page says so rather than implying otherwise.

## GST and billing

`backend/core/gst.py` holds the rates and rules, `invoices.py` holds the
records, `invoice_pdf.py` draws the document.

Rates reflect **GST 2.0** (Notification 09/2025-CT(R), effective 22 September
2025). Two numbers changed in a way that catches anyone working from older
knowledge: the apparel threshold moved from ₹1,000 to **₹2,500**, and above it
the rate is now **18%**, not 12%.

Rate resolution is deliberately **not** an HSN lookup table:

* apparel (Ch. 61/62/63) and footwear (Ch. 64) are **price-banded** per piece
  or pair, so ten ₹800 shirts on one bill are each 5%;
* Chapter 33 has **named carve-outs inside a heading** — 3304 is 18% but kajal,
  kumkum, bindi and face powder are 5%; 3305 is 18% but hair oil and shampoo
  are 5%.

Other decisions worth knowing before changing anything:

* **Money is integer paise.** Indian MRP is tax-inclusive by law (Legal
  Metrology (Packaged Commodities) Rules, 2011), so tax is backed out of the
  displayed price. In floats the total drifts off the printed MRP.
* **Section 170 rounding is per tax head, half-up.** CGST and SGST round
  independently and can legitimately land ₹1 apart. The invoice carries a note
  saying so, because it looks like a bug.
* **Numbers are allocated at issue, never at checkout.** Rule 46(b) requires a
  consecutive series; reserving a number per cart would punch permanent holes
  in it from abandoned checkouts.
* **Invoices are never hard-deleted.** GSTR-1 Table 13 needs the number range
  issued and the count cancelled. Cancelling sets a status.
* **There are three documents, not one.** Tax Invoice (registered), Bill of
  Supply (registered but exempt or composition), and a plain Receipt for an
  unregistered seller. The common mistake is giving an unregistered seller a
  Bill of Supply — that is a *registered* person's document, and CGST Sec 32(1)
  bars an unregistered person from collecting any amount as tax at all.
* **The registration warning is the most valuable thing in the module.**
  Section 24(i) compels GST registration for inter-state supply of goods from
  the first rupee — no turnover floor. Since D2C ships nationwide by default,
  the ₹40 lakh threshold protects almost nobody, and a seller who believes it
  does is in breach from their first order.

`gst.NEEDS_CA_REVIEW` lists three things a chartered accountant should confirm
before a seller files from this, the most important being imitation jewellery
(HSN 7117) at 3% — sources disagreed and the primary CBIC schedule could not be
read at source. It is in the code and surfaced in the UI, not buried here.

## Shipping labels

`labels.py` draws a 4×6" thermal label. Payment mode is the largest element
after the address, because a rider who misses "COD ₹1,499" either fails to
collect or wrongly demands money from a prepaid customer. The return address is
mandatory: an undeliverable parcel without one is destroyed rather than
returned, and RTO runs around a quarter of COD orders.

## Cancellation as a conversation

`cancel_requests.py`. A shopper tapping Cancel raises a **request**, not a
cancellation. The seller is notified, the shopper is handed to WhatsApp, and
only the seller approving actually cancels.

This is a deliberate product decision. Most Indian D2C cancellations are
recoverable — a wrong size, a delivery date, or anxiety about whether the
parcel is moving. A one-click cancel converts every one of those into a lost
sale. Each reason carries a suggested save shown to the seller when the request
arrives, because the difference between saving and losing the order is usually
whether they knew what to offer in the first thirty seconds.

The same shape covers purchase orders, where the counterparty is a supplier.

## Connecting Instagram

`backend/core/instagram.py`. Meta's **Instagram API with Instagram Login** — not
Facebook Login for Business. The difference is the whole point: this flow needs
no Facebook Page. The seller taps Connect, logs in at instagram.com with the
password they already know, taps Allow, and comes back connected. At no point
does the word "developer", "Facebook Page" or "App ID" appear. Buffer, Later and
Publer all onboard the same way in about four screens; that is the benchmark,
and Meta owns those screens, so nobody beats it.

Three things were wrong and are fixed:

* **The authorize URL pointed at a dead host.** `api.instagram.com/oauth/
  authorize` belonged to the Basic Display API, which Meta shut down in
  September 2025. It is `www.instagram.com/oauth/authorize` now. Every seller
  who clicked Connect would have landed on a broken page, and nothing in this
  repo would have noticed.
* **The access token sat in plain account state.** That token *is* the account.
  It is in the encrypted credential store now, with a read path that finds and
  migrates any token saved by the old version, so nobody is disconnected by the
  upgrade.
* **Nothing refreshed it.** Long-lived tokens die at 60 days. A seller who
  connects, posts for a month and then has a quiet month came back to an account
  that was silently disconnected — with no error, because nothing had tried to
  post. `refresh_if_due()` swaps it at 50 days, leaving ten days of slack, and
  a failed refresh keeps the old token rather than throwing away one that still
  has a week left.

`instagram_business_manage_insights` is also requested now. It was not available
on Instagram Login at first, which used to be the one real reason to force
sellers through a Facebook Page. It is available now, so the Page is needed for
nothing this app does.

## Why "Connected" did not mean "will post"

Three separate things were missing between a connected account and a post
appearing. Each failed silently, which is the worst way to fail.

**1. Nothing published the calendar.** `social.py` contained no Instagram code
at all. `post_image` was called from exactly one place — the older Content
Creator module — and even there only when someone hit an endpoint by hand.
There was no scheduler, and `published` was a state in `social.STATES` that
nothing ever set. A seller could connect, approve a week of posts, watch them
sit on the calendar with times against them, and none would ever go out, with
no error anywhere, because nothing had tried. `backend/core/publisher.py` is
that wire, riding the same ticker as the weekly plan and the weekly win-back.

**2. Reels had no publisher.** `post_image` was the only one, and the entire
Social Media Manager is built around reels — the research it rests on says
single images lost 22% of their reach year on year, so the planner deliberately
produces reels. `instagram.post_video` publishes them properly, including the
transcode wait: a container is not publishable the instant it is created, so
this polls with a budget instead of publishing optimistically and getting a
confusing error.

**3. Every generated picture was a PNG, and Instagram accepts JPEG only.**
This is the one that would have broken every photo post on every account
forever. `studio.py` and `content_gen.py` both save `.png`; Meta's
content-publishing documentation says "JPEG is the only image format
supported", and a PNG is refused at container creation with subcode 2207005
before the post exists — an error nobody would have traced back to a file
extension. `media.instagram_jpeg()` now makes a JPEG twin the first time a
picture is published and caches it beside the original. The PNG is untouched,
because the storefront and the editor still use it and rewriting those URLs
would break links already in the world. The same pass fixes the other three
silent rejections: aspect ratio padded into 4:5–1.91:1 (2207009), width clamped
to 320–1440 (36001), quality stepped down under 8 MB (2207004). **Padded, never
cropped** — these are product photographs, and a crop that satisfies Instagram
by removing the top of a kurta has published the wrong picture.

**4. Nothing checked the clip.** The watermark remover re-encodes properly —
H.264, yuv420p, AAC, `+faststart` — but only when it actually removed
something. `clean_video_bytes` says it outright: *"The original comes back when
nothing was removed."* So a clip with no watermark reached Instagram exactly as
the seller downloaded it: possibly `.webm`, possibly VP9, possibly with its
`moov` atom at the end of the file, where Meta's ranged fetch cannot find it
(which surfaces as "could not fetch the media" and sends you looking at your
server instead of at the file). `videotools.reel_report()` now probes every
clip before it goes, and `media.instagram_mp4()` re-encodes the ones that can
be fixed. A clip that is already fine is sent untouched — re-encoding a good
file costs a minute of CPU and a generation of quality for nothing.

The split between **blocking** and **warning** is deliberate. Wrong codec,
wrong container, over 100 MB, under 3 seconds: Instagram refuses those, so the
post fails here with the real reason rather than at Meta with a subcode. Not
9:16, or outside the 5–90 second window: those publish perfectly well and only
cost the Reels tab, so they are the seller's call, not ours.

### Finding out in ten seconds instead of on a Saturday night

`POST /api/instagram/preflight`, behind **Check posting works** on the
Instagram screen. Connecting proves the login worked and nothing else. This
checks, in cost order:

1. the scopes recorded at connect time — `exchange_code` now captures the
   `permissions` field from the short-lived token exchange, which is the **only**
   place Meta ever discloses them (the long-lived exchange drops it, and
   `graph.instagram.com` has no permissions endpoint). Miss it there and the
   question is unanswerable forever;
2. `GET /{ig-user-id}/content_publishing_limit` — part of the publishing
   surface, so it answers the scope question without creating anything;
3. a real media container against a real JPEG this server hosts, which makes
   Meta both check the publish permission *and* fetch the picture. The container
   is never published and expires by itself in 24 hours.

Meta answers media problems with a number rather than a sentence, so the ones
that actually happen are mapped to what to change: 2207052 (cannot download the
picture), 2207005 (not a JPEG), 2207009 (wrong shape), 2207004 (too big),
2207042 (100-posts-a-day limit), 2207050 (account restricted).

**Post now** (`POST /api/social/post-now`), on any scheduled post, sends it
immediately and reports what actually happened. Before it existed, the only way
to find out whether posting worked was to schedule something and wait — for the
time to arrive, and then for the fifteen-minute ticker after it. A forty-minute
feedback loop on a thing that either works or does not is the reason "is it
even posting?" went unanswered for so long.

**Worth knowing: App Review is not the blocker for a tester.** Meta's content
publishing docs list Standard Access as an eligible access level, so an app
with only Standard Access can publish to an account holding an app role — a
tester who has accepted the invite. Advanced Access is needed to serve accounts
with *no* role. The invite must be accepted at **instagram.com in a desktop
browser** (Profile → Edit profile → Apps and websites → Tester invitations); it
does not appear in the phone app, and a pending invite still allows some reads,
which is exactly what "connected but cannot post" looks like.

**Where the seller actually finds it.** This was the gap: the connection screen
existed, worked, and was unreachable. No tile on the home grid, no entry in
`openModule`'s dispatch, nothing anywhere linking to it — a seller could not
have connected their account if they had wanted to. It now lives in the Social
Media Manager, which is the screen where the absence of a connection costs
something, as a strip that says what connecting changes ("the week is planned,
written and scheduled either way; this only changes whether approved posts go
out by themselves"). It is also reachable at `#/module/instagram`. Deliberately
no home tile: connecting Instagram is a step inside planning posts, not a
sixteenth app to choose between. When connected the strip disappears and only
returns to warn that the token expires within a week.

**The two things that make a connection fail**, both now stated on the screen
before the button rather than in an error afterwards: the account must be
**Business or Creator** (a personal account cannot connect, and this is most
failures), and during testing the seller must **accept the tester invite** at
instagram.com → Apps and websites → Tester invites. That invite lives on
Instagram, not facebook.com, which is where everyone looks first.

**What is still required, and cannot be coded around:** Meta App Review for
Advanced Access, because other people's Instagram accounts connect here.
Standard Access covers only accounts with a role on the app — fine for a
handful of design partners, not a business model. Budget Business Verification
(GST or Udyam certificate, 5–15 business days) plus review cycles that Meta now
warns take about 20 days each. The working OAuth flow above is a prerequisite
for passing: the top rejection cause is a screencast that does not show real
data rendered in the product's own UI.

## Social Media Manager

`social.py`. Built on Liadeli, Sotgiu & Verlegh (*Journal of Marketing*, 2023),
a meta-analysis of 1,641 elasticities across 95M observations. The finding that
shapes the module: **the content mix that maximises engagement is close to the
inverse of the mix that maximises sales.** Informational product content has a
+0.580 elasticity to sales; emotional content has −0.073; deals content is
negatively associated with sales.

Consequences you will see in the code:

* pillar mix weighted 60% informational, with offers **capped at 5%** and the
  cap explained rather than silently applied;
* "What's working" features reach rate, saves, sends and DMs. Followers and
  likes are shown small and labelled as not sales signals — only 21% of
  sub-10K accounts grew at all last year, so a seller measuring themselves on
  followers concludes they are failing while selling fine;
* **exactly 5 hashtags** — Instagram capped them in January 2026, and they are
  worth about +2% reach now. Caption keywords do what hashtags used to;
* captions under 30 words, hook capped at the 125-character truncation point,
  and a mandatory comment-CTA question (worth roughly +202% comments);
* Reels and carousels only — single-image reach is down 22% year on year;
* Hinglish in Roman script by default (76% of Indian festive shoppers prefer
  local-language advertising), and every CTA ends in a DM or WhatsApp, because
  that is where Indian D2C actually converts;
* the Shoot List matters more than the scheduler: reach per post *rises* with
  frequency, so the binding constraint is production capacity, not the
  algorithm. One 20-minute shoot atomises into nine assets.

Festival dates in `FESTIVALS_2026` are lunisolar and **must be refreshed each
year, never extrapolated** — marketing blogs routinely get them a week wrong.

## Sellers say what they sell, in their own words

`backend/core/product_config.py`, `smart.py`, `social.py`.

The product-type picker used to be a closed list — clothing, jewellery, food,
handicraft, beauty, home. A seller of blue pottery picked "handicraft" and every
caption the AI wrote afterwards called their work "this handicraft piece", which
is not a thing anyone says. Worse, a brand-new account defaulted to `clothing`
in `social.blank_settings()`, so a candle maker's first caption sold a saree.

Now the picker ends with a free-text box — *"None of these? Type what you
sell"* — capped at 40 characters. Whatever the seller types is what the app
calls their products, everywhere:

* the **Products** form's Category field takes their words as its placeholder
  and its hint now says the category "groups it on your site, and tells the
  caption writer what this is";
* the **Home** screen chip shows it back to them;
* `GET`/`POST /api/product-type` return `label`, `display`, `noun` and `nouns`
  alongside the type, so the front end never has to guess;
* the caption prompt carries `This shop sells: {sells}. Write as a {sells}
  seller would.`, and the offline fallback caption stopped calling everything
  "this piece".

Two rules that cost more thought than they look:

**Never invent a plural.** The first pass derived "blue potterys". `meta()` now
only ever *removes* an ending it can see — `-ies → -y`, `-ses/-xes/-zes/-ches/
-shes → -s`, a trailing `-s` that is not `-ss` — and otherwise uses the seller's
string unchanged for both singular and plural. A word it has not seen before is
left alone rather than mangled.

**Switching type clears a stale label.** `set_product_type(email, type, label)`
drops the old custom words when the type changes and no new words arrive with
it. Without that, a seller who typed "Soy wax candles" and then tapped
"Jewellery" kept selling candles in every caption. The sequence the tests pin
is: `'' → 'Soy wax candles' → (switch to jewellery) 'Jewellery' → (jewellery +
own words) 'Kundan jewellery'`.

## Automatic weekly planning

`backend/core/autoplan.py`. The Social Media Manager plans next week on its own,
once a week, and the seller only has to say yes.

1. **Trigger** — every Saturday at 9am India time by default; the day and hour
   are the seller's choice (Social → Setup). An in-process ticker checks every
   15 minutes, `POST /api/social/autoplan/run` (admin token) is there for a cron,
   and opening the app catches up a run the server slept through. Each week is
   planned at most once. A new account is *armed* on first look and fires at
   the next trigger — deploying on a Friday does not plan everyone's weekend.
2. **Occasions** — festivals whose run-up or day falls in the week (or starts
   soon after), wedding season, the weather season, salary week.
3. **What is already planned** — posts on the calendar for that week count
   towards it; cancelled and skipped ones do not.
4. **Sales** — the last four weeks against the four before, anchored on the
   last date in the data. Winners get the proof beats (a real person using it,
   someone already bought it); strugglers get the reveal and the detail/answer
   beats, because informational content is what moves a sale. No sales data →
   stock level, labelled as such.
5. **Decide** — the week's total is the cadence (2 / 4 / 6) and is never
   exceeded: 2 of 4 already planned means exactly 2 are added, on the best free
   days, one a day, in arc order. Max two posts per product.
6. **Product Studio** — each photo post carries the exact image prompt built
   from the product's own photo and the brand aesthetic (`studio.preview_prompt`);
   each reel carries its shot list and a paste-ready video prompt. No picture is
   drawn at plan time.
7. **Approval panel** — a header card for the week (Approve all / Details /
   Cancel) and one card per post (Approve / Details / Cancel).

**Approve** (`POST /api/social/approve-ready`): a photo post gets its picture
generated, cleaned and scheduled. A reel is marked `approved` and a task goes to
the **top of Home**: copy the prompt → open Google Flow → paste, generate,
download → upload the clip here → Save & schedule
(`POST /api/social/schedule-ready`). A picture that cannot be made (no engine,
cap reached) leaves the post `approved` with a photo task — never scheduled
with an empty frame. Tasks close themselves when their post is scheduled or
cancelled.

## The video prompt

`social.build_video_prompt()`. The prompt is pasted into Google Flow, and a
video model does exactly what the prompt says — so everything wrong in the
output was written in the prompt.

Three things were, and are fixed:

* **It described a post, not a video.** Saying "Instagram Reel, 9:16" made the
  model draw the app: a phone frame, a caption bar, a username. The prompt now
  asks for a video and states the framing as *vertical, fills the frame*
  — no platform named anywhere.
* **It asked for on-screen text.** Every clip came back with a line of white
  type across the middle, in the model's own font, usually misspelled. The line
  is now `TEXT: none` and the words live in the caption, where they can be
  edited.
* **Every clip was cinematic.** A slow push-in on a hero object is the right
  film for one post out of eight and a parody by the third. `REEL_STYLES` holds
  eight: hands demonstrating, quick cuts, making it, packing an order, styling,
  before/after, a customer's story, talking to camera — each with its own brief
  and pace. `_reel_style()` picks one from a hash of product, pillar and date,
  so a week's plan varies by itself and the same post always re-renders the
  same way.

The shot list is capped at three beats and the prompt says to fit all of it into
`AI_CLIP_SECONDS` (8) — a six-beat list in an eight-second clip is why generated
video comes back as a slideshow.

## Watermark remover

`backend/core/watermark.py`. Every generated picture, every clip we generate and
every clip uploaded for a reel goes through it. It removes only the *visible*
corner mark (Flow/Veo, Kling, a sparkle): position (hugs a corner), look (light,
low-saturation strokes brighter than what is behind them) and shape (small,
stroke-like, isolated) must all agree — and for video, the mark must stay put
while the picture moves. Anything else is left untouched; a picture with no mark
comes back byte-for-byte. Removal is OpenCV Telea inpainting on the corner only;
clips are re-encoded to H.264 with ffmpeg (`imageio-ffmpeg` ships one) keeping the
audio. The clean copy is saved under a new name and the original upload kept.
Invisible provenance (SynthID/C2PA) is not touched, and posts keep their AI flag.

**Video cleaning cannot take the server down.** Cleaning a clip used to run
inside the web server and peaked at ~730 MB for an 8-second 1080×1920 reel, plus
~340 MB in ffmpeg — more than a 512 MB Render instance has. The server was
killed mid-request, the host answered 502, the app showed "the server is waking
up", and retrying the same upload did it again. Now:

* detection keeps only the four corner crops of the sampled frames, built one
  frame at a time;
* decoder, OpenCV and x264 are capped at 2 threads (`WATERMARK_THREADS`), and
  x264 runs `ultrafast` with no look-ahead (`WATERMARK_X264` to change);
* the whole job runs in a **child process** (`python -m backend.core.watermark`)
  that puts itself first in line for the out-of-memory killer, with a timeout
  (`WATERMARK_TIMEOUT`, 240 s);
* before starting it checks the container's free memory against what a clip
  of that size needs (`video_need_mb`, ~306 MB for 1080p) and skips with a
  plain reason if there is not enough;
* the app attaches the clip unchanged (`clean: false`) if the cleaning step
  fails for any reason, and tells the seller the mark was not checked.

Measured: the web server stays at its normal ~140 MB during a clean; the
cleaner and encoder together peak at ~275 MB. Uploads are read in 1 MB pieces
and stopped at the size cap (48 MB for video).

**Filled icons, and shots that barely move.** The first version knew text-like
marks. Gemini's four-point sparkle is mostly interior, and video compression
softens its edges: on a moving shot only its rim came off, and on a locked-off
product shot — most AI clips — nothing was found at all. Now detection also
takes a coarse pass (brighter than its surroundings at the scale of the mark
itself, not just at an edge), fills the inside of what it finds and grows the
mask a little further, so tips and middle go with it.

**"Still see a watermark? Show us where."** Under the clip, in the reel task
and in the post editor. The seller picks a corner, `POST /api/social/reclean-video`
runs the remover again on the ORIGINAL upload (kept as `video_original_url`)
with `corner=` — which relaxes what counts as a mark in that corner only:
fainter, smaller, and judged as less colourful than its surroundings rather
than grey. A corner with nothing in it is left exactly as it was and says so.

## The purchase order, end to end

**Raising one.** Two ways in, one shape out. The replenishment check raises
drafts by itself; *Create purchase order* is the seller writing one — supplier,
then each line picked from a dropdown of **their own inventory** (name, unit and
last rate fill themselves, the quantity starts at that item's DOQ), terms, and
either *Create & send* or *Save as draft*. A line keeps its `inventory_id`, so
receiving the order later can post the stock against it; a free-typed line is
still allowed for a first order from a new supplier and simply cannot restock.

**Approving one.** Approve SENDS: the email the content writer drafted, the PO
as a PDF attachment, to the address in the Supplier module. No draft to read
first — *Details* is where the mail is, editable, for the times that matters.
Every waiting PO is its own card in the Approval panel, hand-written drafts
included.

**Tracking one.** `draft → mailed → replied → confirmed → received`, plus
`open` (approved, but no mailbox is connected) and `cancelled`. `PO_NEXT` in
supply.py says which move is legal from where; the Suppliers page gathers POs
under those headings and shows only the moves that apply. Receiving posts the
ordered quantities back into stock. The old `sent`/`shipped` names still read
correctly (`PO_STATUS_ALIASES`).

Marking *Replied* is a button today. Detecting it automatically needs to read
the mailbox the supplier replies into — the seller's own inbox, since the order
now goes out from their address — and reading a seller's mail is a bigger
permission than sending on their behalf. It waits for that decision rather than
a half-working guess.

**Cancelling one.** Any PO that has not been received can be called off
(`replenish.cancel_po`). If it already went to the supplier the dialog offers to
tell them, and the content writer writes that mail with the PO number in it; the
history line records both the cancellation and whether the supplier was actually
told, because "cancelled" on a screen means nothing if a crate still arrives on
Thursday. A PO that never left the shop says so instead.

**The signature.** Optional, uploaded on the Suppliers page, drawn above
"authorised signatory" on every PO PDF. Without one the PO still carries the
shop's name.

## The purchase order comes from the seller, not from us

`backend/core/seller_mail.py`. A PO that arrives from `no-reply@someapp` is an
order from a stranger. The supplier already knows the shop's address — it is on
their WhatsApp, their invoices, the last twenty orders — so that is the address
the order has to come from, or it lands in spam and nobody rings to confirm.

The seller connects their mailbox once, on the Suppliers page: address plus an
app password. `guess()` fills the host and port from the domain (Gmail, Outlook,
Yahoo, Zoho, iCloud, Rediffmail; a business domain gets `smtp.<domain>` as an
editable suggestion). Connecting performs a real login and sends a real test
mail to the seller's own address — "connected" is something they can see in
their inbox, not a claim this app makes. Credentials are encrypted with the same
Fernet key as every other third-party credential (`secrets_store`) and are never
shown again.

`replenish._deliver()` then tries the seller's mailbox first and falls back to
the server's SMTP account, and records which one carried it, so `from` on the PO
is the address the supplier will actually reply to. Send-only: this never opens
the seller's inbox. Failures come back as instructions ("Gmail refused that
password — Security → App passwords"), not as SMTP exception text.

Setting `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASS` / `SMTP_FROM` is
still worth doing: it covers password resets and digests, and it is the fallback
for accounts that have not connected a mailbox of their own.

## Local time, by country

`backend/core/localtime.py`. Every `scheduled_at` in this app is naive
wall-clock time, and the server is not where the seller is (Render runs UTC).
The account picks a country; that maps to one IANA zone, and the weekly planner
(`autoplan.now_local`) and the slots `social.build_week` writes both run on it.
One zone per country on purpose — picking a state is an extra question for a
difference that matters in five countries, and the zone chosen for those is
named in the list. Changing country does not move posts already scheduled:
7:00 pm stays 7:00 pm.

## Purchase orders on Supabase

`purchase_orders` in supabase/schema.sql has eleven columns; a PO carries more
than that — the supplier it goes to, its note, its history, whether it was
raised automatically. PostgREST refuses a row with any column the table does
not have, so writing the whole PO failed on every live account (a 500,
`TransportProblem at db.py:201`) while passing every local test, where POs are
JSON with no columns at all. `supply._po_insert()` / `_po_patch()` now write
the table's own columns to the table and keep the rest of each PO with the
account's other data (`smart_po_extra`), merged back in `get_purchase_orders`.
No migration is needed; adding the columns later changes nothing.

`scripts/test_supabase_mode.py` runs the app against a fake Supabase whose
tables have exactly the columns in schema.sql and which refuses NaN — the two
things local JSON mode cannot catch. Any row the app writes to a real table is
covered by it.

Tests: `python scripts/test_autoplan.py`, `python scripts/test_watermark.py`.

## The approval panel, staffed

`personas.py`. Every insight is attributed to one of five managers — Social
Media, Operations, Supply Chain, Marketing, Brand — and the copy is rewritten
in that manager's voice: recommendation first, reasoning second.

The point is not decoration. A card that says "Reorder 4 items below reorder
point" makes the seller work out who would have told them that and what happens
if they ignore it. A card headed **Operations Manager** saying *"Place an order
for 4 items before we run out — the tightest is down to 11 days of cover"*
answers both before it is read.

The copy is written, not generated. Sending each card through an LLM would be
slower, non-deterministic, cost money on every panel render, and produce worse
sentences than writing them once by hand.

`dress()` only ADDS fields. The original `title` and `detail` survive untouched,
because History, the email digest and the Today strip still render those.

Three new cards exist so that every desk has something real to say:

* **overstock** — the mirror of the reorder card, and the one nobody builds.
  Running out is loud; a customer complains. Overstock is silent: the money
  simply is not there when the seller wants to buy what IS selling. Skips items
  with no sales history rather than guessing.
* **supplier_risk** — items with a single supplier and no alternative on file.
  Also the only honest price benchmark a small seller has.
* **festival** — fires on the campaign START date, not the festival date. A
  Diwali card that appears on Diwali is useless.

## Design language

Product Studio has a second image bucket, separate from product photos: pictures
whose *look* the seller wants. Their packaging, their shop, shots they admire.

A seller can rarely write "soft north light, warm sand, generous negative space"
— but every one of them can point at five pictures and say "like this". The
vision model reads those references and writes the aesthetic; that text then
outranks the preset `look` dropdown in every generated image.

Each product's own photographs get the same treatment, into `material.seen`.
This is the step that decides whether a generated image resembles the item that
actually ships or a plausible invention of one — the model is told "deep maroon
Banarasi silk with gold zari butis and a scalloped hem" instead of "a lehenga".

`image_prompt()` stacks three sources in decreasing authority:

1. what the product actually looks like (`seen`),
2. the brand's aesthetic (`aesthetic`),
3. the Social Media Manager's pillar and format, translated into camera
   direction — a "product in detail" carousel slide and a "behind the scenes"
   reel cover are not the same photograph.

The preset look is the fallback, used only when nothing has been read.

Generation runs through Cloudflare Flux Schnell when configured: about 500
images a day free, then roughly Rs 0.04 each against gpt-image-1's Rs 3.70. On
an unlimited Pro plan that difference is the whole margin — 200 images a month
costs Rs 740 of a Rs 999 subscription on OpenAI, and Rs 8 on Flux.

`generate_image_only()` exists separately from `make_post()` because the two are
wanted at different moments: a seller planning a week wants pictures for slots
that already have captions, and writing a second caption over the first is
actively unhelpful. Planned posts carry an empty image slot filled on demand —
generating four images every time someone presses "Plan my week" would spend the
free daily allowance on posts they may skip.

## Free AI

`aiprovider.py` puts a provider chain behind every text call: **Puter**
(when `PUTER_AUTH_TOKEN` is set) → Cloudflare Workers AI (10,000 neurons/day
free) → Groq (1,000 req/day) → Gemini (1,500 req/day) → Hugging Face →
OpenAI → a deterministic template that needs no network.

Puter ([github.com/heyputer/puter](https://github.com/heyputer/puter)) is
reached through its OpenAI-compatible endpoint
`https://api.puter.com/puterai/openai/v1` with an auth token from the Puter
dashboard; one token reaches GPT, Claude and Gemini models, billed to that
token's Puter account. `PUTER_MODEL` sets the everyday model and
`PUTER_WRITER_MODEL` the one used for customer-facing copy. When the server has
no provider, the browser can fall back to `puter.js` (the seller's own Puter
account signs in and pays); turn that off with `AI_BROWSER_PUTER=off`.
`AI_PROVIDER_FIRST=<name>` moves any provider to the front.

Every call declares a `sensitivity`. `"public"` is copy written to be
published, so free tiers are fine. `"private"` is anything derived from a
seller's own sales or customers (a PO email included), and may only reach
providers marked `trains=False` — which excludes Gemini's free tier. It is a
required argument rather than an optional flag because getting it wrong leaks
a seller's revenue into somebody else's training set.

**The content writer** (`writer.py`) is one system prompt used everywhere text
is written for the seller: plain, specific, no invented facts, a list of banned
filler phrases, and the brand voice from Product Studio and the site. It backs:

* **Website** — the seller writes a sentence or two about the shop (*About your
  shop*), and *Write my website* drafts the tagline, hero, story, promises,
  newsletter line and SEO/WhatsApp text; each line is ticked on or off before
  anything changes.
* **Product description** — description and key points from the name, category,
  price and optional notes.
* **Every other text box** marked `data-ai` gets a ✨ *Write with AI* / *Improve
  with AI* button with Use / Try again / Shorter / More detail.
* **PO emails** to suppliers.

Environment: `PUTER_AUTH_TOKEN`, `CF_ACCOUNT_ID` + `CF_API_TOKEN`,
`GROQ_API_KEY`, `GEMINI_API_KEY`, `HF_API_TOKEN`, `OPENAI_API_KEY`. None are
required — the app writes usable copy with none set.

## Media storage

`media.health()` **probes** Storage and creates the bucket if missing, rather
than inferring safety from `SUPABASE_URL` being set. "Configured but the bucket
does not exist" looks identical to "working" from outside and loses every
upload — which is the original vanished-images bug wearing a different hat.

## Cancellations

`backend/core/cancellations.py`, computed from the seller's own storefront
Orders (`GET /api/cancellations`), surfaced as a KPI beside Revenue on Sales
Analytics with a breakdown behind it.

**Cancelled orders are excluded from the sales dataset and from every insight
built on it** — `storefront.SALES_STATUSES` has always dropped them. This page
is the only place they are counted, so its numbers deliberately do not tie to
Sales Analytics.

The design follows what actually costs money in Indian e-commerce rather than
just counting rows:

* **Stage, not just count.** An order killed before packing costs the sale; the
  same order cancelled after dispatch costs freight out, freight back and a
  week of blocked stock. Stage is derived from the order's own status history,
  so the seller never has to record it.
* **Reason captured at the moment of cancelling.** Asking later never works. A
  cancellation with no reason is counted as "Not recorded" and shown as its own
  bar, and `reason_coverage` reports how much of the picture exists — a reason
  Pareto built on half the data is a confident lie.
* **Whose side it was on** (seller / buyer / courier), because only seller-fault
  is directly fixable.
* **COD vs prepaid**, the most informative cut in India: Shipway's FY25 data
  (Unicommerce subsidiary, cities with ≥5,000 non-prepaid orders) puts COD
  return-to-origin at **26%** against **under 2%** for prepaid.
* **`MIN_DENOMINATOR = 20`.** Below that it reports counts and rupees only. At
  50–500 orders a month, "this product has a 40% cancellation rate" usually
  means two out of five.
* **Rupees beside every percentage**, and weekly buckets rather than daily.

Not yet built, and the natural next steps: RTO as a stage of its own (an order
that shipped and came back is not the same as one cancelled at the door),
marketplace cancellations via the column mapper, and a repeat-offender list
keyed on phone number.

## Password reset

`backend/core/password_reset.py`, for sellers (`/api/forgot`, `/api/reset`) and
for shoppers on a seller's store (`/api/shop/<handle>/forgot`, `.../reset`).
Only a SHA-256 hash of each token is stored, single use, one-hour expiry, and
the reply is identical whether or not the address exists. A shopper reset also
revokes every live session for that shopper.

## Product variants

A shirt is not one thing to count. `products.py` carries up to two option axes
(`options`: Size, Colour) whose cross product is the `variants` matrix — each
cell a real record with its own SKU, stock, and optional price override.

* Editing the axes rebuilds the matrix and **carries over every cell already
  filled in** (`build_matrix`), so adding XL never wipes twelve rows.
* Product-level `stock` becomes the roll-up of the matrix, so every existing
  caller (Supply, analytics, the tiles) keeps reading a correct total.
* A cart line for a variant product **must** name a variant — `price_cart`
  returns `reason: "choose_variant"` rather than guessing a size.
* Orders decrement the individual cell; `name` on the line stays the canonical
  product name so every roll-up keeps matching, with `display_name` for humans.

## Guest checkout

Forcing a first-time cash-on-delivery buyer to invent a password was the most
expensive rule in the codebase. `storefront.guest_customer()` creates — or
reuses — a real customer keyed on the phone number the parcel needs anyway, with
no password set. Guests appear in RFM and Win-Back like anyone else, get a
session back so "your orders" works, and can claim the account later by setting
a password (`register()` upgrades a guest row instead of refusing it).

## Link previews

`sitebuilder.seo_meta()` + `_meta_tags()` in `main.py` render real `<title>`,
description, canonical and Open Graph tags per store and per product, so a link
pasted into WhatsApp arrives as a card rather than grey text. Each product has
its own address at `/s/<handle>/p/<id>`, and each store a `sitemap.xml`.

## The schedule, and why "it works while I have the site open" is the bug

Three jobs run on a clock: the weekly plan, the weekly win-back, and publishing
posts whose time has come. They shared one in-process ticker — a thread inside
the web process, every fifteen minutes.

**A thread inside the web process only runs while that process does.** It
restarts on every deploy, and on a free instance it stops entirely fifteen
minutes after the last visitor. So a 7pm post went out only if somebody
happened to have the app open at 7pm. The schedule was not broken; it was
conditional on someone watching it, which is worse, because it works whenever
you check.

`POST /api/admin/tick` is one URL that runs all three. Point a cron at it every
fifteen minutes and both halves are solved: the jobs run, and the request keeps
a sleeping instance awake. `render.yaml` now ships that cron, so a fresh
blueprint deploy has it from the start.

Small things that matter for cron services specifically: **GET works as well as
POST**, because most free schedulers only send GET, and **`?token=`** works as
well as the `X-Admin-Token` header, because several cannot set a custom header.
Same `ADMIN_TOKEN` either way, and without it the endpoint refuses everyone — it
never defaults open. Each job is caught separately, so a week that cannot be
planned never stops today's post from publishing.

`GET /api/admin/schedule` answers "is the schedule actually alive", because
"it is not posting" and "nothing ever ran" look identical from outside and
guessing between them wastes days. It reports whether the in-process ticker is
running in this process, when the last tick was, how many minutes ago, and a
plain `healthy` verdict.

### The app now knows its own address

**This is why nothing was publishing in the background.** Meta fetches the
picture and the clip from us, so a post needs an absolute `https://` address —
a stored path like `/generated_images/x.jpg` means nothing to it. Inside a web
request that address is obvious. The ticker has no request, so it read
`PUBLIC_BASE_URL` from the environment: a variable documented nowhere and set
in no deployment. Every background publish failed with *"the media is not on a
public https address"*, which reads like the seller misconfigured something and
was in fact ours.

`publisher.remember_base_url()` now learns it from the first real request and
keeps it on disk, so it is right with nothing to configure. `PUBLIC_BASE_URL`
still wins when set, for a deployment behind a proxy that rewrites Host, and
localhost is never allowed to overwrite a real address.

### Planning a week decides from the calendar, not from a flag

`autoplan.due()` used to ask *"have we already run for this week?"* — a flag set
once and never revisited. So a seller who planned a week and then deleted the
posts had an empty calendar and an app convinced its work was done. The week
stayed empty until the next Saturday and nothing said why.

It now asks the only question that matters at the moment of execution: **does
this week actually have the posts it is supposed to have?** If the calendar is
short of the seller's cadence there is work to do, whether or not we did some
earlier — and `plan_week` already adds only the shortfall, so a week missing two
posts gets two, not a duplicate set.

The cap and the cooldown are the other half of that. Deciding from reality means
a week emptied deliberately would be refilled every fifteen minutes forever,
which is the app arguing with its user. `REPLAN_COOLDOWN_HOURS = 6` gives them
room to finish whatever they were doing; `MAX_PLANS_PER_WEEK = 3` makes the app
accept that they meant it and leave them alone until next week.

### Posting something real, on purpose

Two different questions, two different tools. **Check posting works** proves the
whole chain without putting anything on the profile. **Or put a real test post
up now** (folded away under it, and on the Instagram screen only) answers the
other one — does a post actually appear, with my caption, the right way up —
and the only honest answer to that is a real post. It says plainly that it is
permanent from Instagram's side and the seller deletes it themselves. There is
also **Post now** on any scheduled post, which sends that specific post
immediately instead of waiting for its time.

## Win-back, weekly, without being asked

`backend/core/winback_auto.py`. The win-back card used to sit in the Approval
panel whenever the data happened to contain at-risk customers, saying "Approve
→ download campaign". Two things were wrong with that.

It was **passive** — identical week after week until the seller happened to
look. The whole value of a win-back is that it is timely: a customer who last
bought 70 days ago is reachable, and the same customer at 140 days is a
stranger. Nobody remembers to check on a Tuesday.

And it **ended in a spreadsheet**. A seller who downloads an Excel of messages
then has to send them one at a time from an app this one cannot see, so nothing
is measurable, the send usually never happens, and the feature quietly proves
itself useless.

Now it rides the same weekly clock as the social auto-plan (one ticker, not
two — `autoplan._loop` runs both, with separate error handling so neither can
stop the other). Monday 10am by default, in the seller's own timezone, chosen
to be a different day from the Saturday social plan: two decisions landing in
the panel at the same moment means one of them gets rubber-stamped. A missed
run catches up when the seller next opens the app.

Each run reads their own sales history for who has gone quiet, writes each
message against what that person actually bought, and leaves **one** card in the
Approval panel. Approving SENDS — from the seller's own mailbox (`seller_mail`)
— and records who was contacted so `winback_proof` can measure what came back.

**The cooldown is the most important part of the file.** An at-risk customer
stays at-risk, so a weekly job with no memory mails the same person every Monday
forever. That is not a campaign; it is how a small shop's domain reaches a spam
folder permanently, and it would look like it was working right up until it had
destroyed their deliverability. `COOLDOWN_DAYS = 45`, read from the campaigns
this app actually recorded, pending ones included — the seller was handed
tap-to-send links and we do not know whether they used them, so mailing again on
the assumption they did not is the wrong way to be wrong. The seller is told how
many were held back, because otherwise "only 4 customers" is indistinguishable
from a bug.

A run that finds nobody, or fewer than `MIN_BATCH`, produces no card at all. A
card that says "0 customers" every Monday teaches the seller to ignore the
panel. A batch is capped at `MAX_BATCH` and sorted by value first, so the cap
drops the smallest customers rather than whichever ones the dataframe sorted to
the top. Skipping a week throws the batch away **without** marking anyone as
contacted, so they stay eligible next week.

It never sends by itself. Everything else in this app asks before acting on a
seller's behalf, and a message going to their customers in their name is the
last place to make an exception.

`scripts/test_winback_auto.py` — 71 assertions, most of them about the cooldown.

**Also fixed here:** `autoplan.run_due()` ended with `now_local(email)`, where
the loop variable was called `account`. Every scheduler tick raised NameError
*after* doing the work, so the planning happened but the ticker had never once
reported a successful run and `/api/social/autoplan/run` returned 500.

## Win-back proof loop

`backend/core/winback_proof.py`. The seller ticks "I've sent it"; the campaign's
target ids and date are snapshotted; every later refresh of the sales data
answers how many came back and what they spent in the following 30 days. The
headline lands on the home screen. The method is stated on screen rather than
implied — it is not a controlled test, it is what their own sales data says.

## How much screen a phone actually has

The app was legible everywhere after the UI pass and still asked for four or
five screens of scrolling to reach anything. Length was the last thing making it
feel heavy. Measured section by section at 390px, the three biggest costs were
navigation, a list with no ceiling, and tools carried on every row.

| | before | after |
|---|---|---|
| Home (21 tasks piled up) | 7,331px | **4,412px** |
| Suppliers & Purchase Orders | 5,625px | **4,517px** |
| Inventory | 3,249px | **2,667px** |

### Twelve doors, on a phone

The module tiles are the app's navigation, and as two columns of cards they
measured 221–260px each: twelve across four groups came to **1,975px**, two and
a half phone screens of doors before the seller opens one. A card earns that
space when you are choosing between things by comparing them. Nobody compares
"Orders" with "Website Builder" — they are looking for the one they came for.

On a phone each door is now a row: icon, name, what it does, its state, read
down like a list, the way every phone OS presents a list of places to go. Same
twelve doors, same words on each, nothing hidden or folded — **1,121px**, and
every one reachable in a single flick instead of three. Above 720px they are
cards again, where the width makes the comparison worth having.

The locked badge shrank with them: "Add your reviews first" wrapped to three
shouting lines in a row and pushed the module's own name onto two, so it says
"Needs reviews" and lets the group heading carry the instruction.

One trap worth recording — a rule 600 lines further down set two columns and a
132px minimum height *after* the phone rule, so the first attempt changed
nothing. The tiles' column count is decided in one place now.

### A morning list needs a ceiling

On an account that had let work pile up — 21 tasks — the Today card measured
**3,412px**. Four phone screens of list, on the card whose entire job is
answering "what do I do now". Past about six rows a list stops being an answer
and becomes a backlog, and a backlog is exactly what a seller opens this app to
avoid looking at.

Six rows, in the order they already come in, and the rest behind "15 more
waiting". The headline still counts every one of them, because the count is the
honest number — it is the reading that is capped, not the truth. **1,336px.**

A task's own text carries its deadline inline ("Make the reel for Linen Dupatta
— goes out Mon 14 Sep, 7:00 PM"), which is right in an email digest and wrong in
a list, where it wrapped to three bold lines and made a 200px row out of a
one-line job. The deadline reads as context underneath now. The server's wording
is untouched; this is a display decision.

### Tools on every row, for a screen nobody edits on

An inventory card measured **447px, more than half of it buttons** — six items
came to 2,731px, 84% of the whole Inventory screen. Editing an item, recording
waste against it and deleting it are real, and they are not what that screen is
*for*: someone checking stock between customers is not editing anything.
Carrying all three on every card charged the common case for the rare one.

They moved behind the same disclosure as the arithmetic, so one tap gives
everything about that item and the resting card is the five lines that answer
the question the seller came with. **350px.** "Use the suggested numbers" stays
in the open — it only appears when the sales data actually has something to
suggest, and it is a prompt rather than a tool.

The same trade on a purchase order, whose seven fields each became a full-width
line: who, how much and where it has got to stay out; when it was raised, how
many lines it has, and the PDF/Excel/cancel controls go behind "More". Approve &
send, Details and the next workflow step stay in the open because they are the
order's whole point. **1,521px → 1,109px.**

And the days-left explanation — four sentences of arithmetic above everything,
on every visit, answering a question a seller asks once — was folded on the
Inventory screen and left open on Suppliers. 147px, a fifth of a phone screen
before the first useful pixel. Folded on both now.

## One tap, and the tap is the whole wait

Approving used to mean: open a blocking overlay, hold the seller there for the
entire server round trip — which for a photo post is an AI drawing a picture on
half a CPU — then refetch the whole app state, then refetch the social plan,
then repaint. The seller taps Approve and watches a spinner for several
seconds, having already made the only decision that needed them.

Measured in a headless browser with the approve call held for seven seconds,
which is roughly what a picture costs on a small dyno:

| | before | after |
|---|---|---|
| one tap, seller free after | ~7s | **0.20s** |
| Approve all (3 cards) | ~21s | **0.21s** |

The decision is the seller's part. The work is ours. `runInBackground()` takes
the card out of the list on the tap, animates it away in 180ms and runs the
request behind them, two lanes at a time. Nothing blocks. Every approve,
dismiss and cancel in the app goes through it — posts, whole weeks, purchase
orders, win-back lists.

### The honest half

A card that vanished on a promise and never came back is worse than a spinner,
because the seller believes a thing happened that did not. So a failed job puts
its card back, at the top, wearing what went wrong and when — *"This did not go
through 4 minutes ago: the picture could not be drawn"* — and its button reads
**Try again** rather than pretending this is the first attempt. The record is
kept in `localStorage` so it survives a reload, because the failure outlives the
page that saw it.

Two distinctions that took more thought than the happy path:

**A dropped connection is not a failure.** A 4xx/5xx is the server saying no.
But `status: 0` is the connection dropping, and that can happen *after* the
request landed — the purchase order is already in the supplier's inbox and only
the reply was lost. None of these endpoints is idempotent, so that case says
*"We could not confirm this — check before sending it again"* and its button
reads **Check, then try again**. Telling that seller "this did not go through"
is how a supplier receives the same order twice.

**Closing the tab is the one promise the queue cannot keep.** Jobs survive
moving around the app — the panel lives outside the view that modules repaint —
but the work is client-driven and dies with the page, silently, with no failure
record because the catch never runs. So `beforeunload` asks. It is the only
thing in the app that does.

### The reel that would never go out

Reported as: *"If I approve a reel from the approval list and then go to Social
Media Manager and change things and save, it is not scheduling."* It was not.
Two bugs stacked:

The editor asked **"is this an approved reel?" before "does it have its
media?"**, so an approved reel whose clip was already uploaded was only ever
offered "Open the video task" — never "Save & schedule". And plain **Save** only
patched the fields. The post stayed in the `approved` state forever, and nothing
publishes from there: `publisher.due_posts()` selects on `scheduled`. The post
silently never went out, and nothing said so.

Ready now beats reel-ness, and Save finishes the job — there is no case where a
seller edits an approved, media-complete post and means "and do not put it in
the calendar". Where it cannot schedule, it says why instead of succeeding
silently. Three smaller fixes came with it: `mediaMissing()` is asked rather
than captured once (as a const it was wrong the moment the seller uploaded a
clip without closing the popup, which is the ordinary path); the buttons change
the instant a clip lands, on the free path *and* the paid one; and "Save &
schedule" stopped sending only `post_id` and `scheduled_at`, which is why a
seller who rewrote their hook and pressed the green button watched the edit
vanish.

### An upload bar that is telling the truth

`fetch()` cannot report how much of a request body has gone out, which is why
there was nothing to show. A 40MB reel on Indian mobile data is the better part
of a minute, and all the seller had was a spinner — the same spinner the app
shows for a 200ms save. An indeterminate spinner over a long upload is a lie of
omission: it says "wait" without saying "for how long", so the only rational
reading is "this has hung".

Uploads use `XMLHttpRequest` now, and the bar is real bytes sent. It sits inside
the clip slot and the picture frame rather than behind a modal, because the
place the file is going is the thing the seller wants to look at while it goes.
Past 100% it switches to indeterminate and changes its label — *"Checking the
clip for watermarks…"* — because 100% is not "finished", it is "your phone is
done, ours is not", and saying the first when you mean the second is how a
progress bar loses a seller's trust for good.

### The first hundred milliseconds

Everything above is about how long the work takes. This is about whether the app
answered the finger at all. iOS's rule is that a control responds to touch
immediately and visibly — not when the work finishes, not when the network
answers. Below roughly 100ms a response is experienced as instantaneous; above
it, as the app deciding whether to bother. Most of "this feels slow" is not slow
work, it is a control that sat there looking dead while the work happened.

`:active` fires on touch-down, so it costs one rule and no JavaScript and can
never be late. 60ms in, 150ms out — it moves under the finger and does not
flicker on release. Rows and tiles got it too; they were the ones that felt
dead. Safari's own tap highlight is turned off, because it arrives ~300ms after
the touch, on top of the app's own feedback, late enough to read as lag. And
`touch-action: pan-y` on the scrolling lists stops a swipe that starts on a tile
from leaving it looking pressed all the way down the page.

### Eight ways an optimistic queue lies to you

The queue worked, and then it was reviewed adversarially, which is where the
expensive half of this feature was. All eight are now fixed and pinned by tests;
the two that mattered most:

**A whole week could vanish.** `approveWeek` filtered the week's posts out of
the list and *then* looked each one up to decide whether it was a reel — by
which point the lookup could only ever return undefined. Every job carried a
null card, so the failure path had nothing to put back. Approving a week on
patchy 4G gave the seller seven toasts saying the posts were "back in your
approvals" over an empty panel, and they believed a week of posts was scheduled.
Only a reload recovered it. Measured after the fix: 2 of 2 cards restored,
correctly marked *unsure* because the connection dropped rather than the server
refusing.

**The same card could be sent twice.** The bulk bar holds the list as it was
when the panel last painted, and approving one card does not repaint it — so
"Approve all 9" could re-send a post approved a moment earlier. Two lanes makes
those genuinely concurrent: two AI pictures billed, or one supplier emailed the
same order twice. One job per id, ever, and the bar now counts what is actually
left. Its sibling was worse: "Dismiss all" stayed live over an emptied list,
still wired to the old nine, and for posts its branch sends `cancel` with no
confirmation — a mis-tap four seconds after "Approve all" cancelled the nine
posts the seller had just approved.

The other six: a stale read of the app state could overwrite a fresher one and
paint an approved card back as undecided; a failure record could outlive its
card and attach itself to next week's insight under the same id (`"winback"` is
a fixed string) — pruning plus a 3-day TTL; work finishing after the seller
opened a different post wrote into whichever popup was open, painting post A's
picture into post B's frame with a button that scheduled A at B's time — popups
now carry the id they belong to; there were *two* functions building the
"Save & schedule" button and the one the picture paths used discarded the
caption; the paid clip generator never refreshed the buttons, so a seller who
*paid* for a clip was still told "This reel has no clip yet"; and cancelling a
failed post did not clear its failure.

`scripts/test_instant_approve.py` (65 assertions) holds the whole thing.

## The UI pass, measured on a 390px render

A seller reported three things: the Social Media popup slid sideways under a
thumb, the inventory table was unusable on anything but a desktop, and the Home
screen had two competing to-do lists. Each turned out to be an instance of
something general, and the general thing is what was fixed. Every number below
was measured in a headless Chromium at 390×844, not estimated.
`scripts/test_ui_polish.py` (55 assertions) guards the lot.

### A grid column that will not shrink

`repeat(7, 1fr)` is shorthand for `repeat(7, minmax(auto, 1fr))`, and `auto` as
a minimum means *min-content*: a column refuses to go narrower than its longest
unbreakable word. The month calendar's cells held "Chaturthi" and a "REEL"
chip, so the grid measured **405px inside a 360px card** and the whole Social
screen dragged sideways. `minmax(0, 1fr)` on `.cal-grid` and `.cal-dow`, plus
`min-width: 0` on the cell and `flex: 0 1 auto` on the chip that was holding
the column open: 405px → 360px.

The same sweep found two more in popups. `.modal-actions` was
`justify-content: flex-end` with `nowrap`, which overflows to the **left** —
the one direction nothing can scroll to — putting "Close" 29px past the edge of
a 306px popup, clipped and untappable. And the Shoot list's three-column yield
table measured 410px in the same 306px box.

The systemic fix is `.modal-body { overflow-x: clip }`. It used to be
`overflow-x: auto`, which turned any slightly-too-wide child into a popup that
slid under a thumb. `clip` stops the drag without creating a scroll container,
so a `.table-scroll` inside can still scroll deliberately where a wide table
genuinely belongs. No popup can do it again.

### A control whose only explanation is a tooltip

A `title` attribute is a hover, and a phone has no hover. Sweeping all fourteen
modules turned up **nine buttons that were a bare icon and a tooltip** — and on
a phone the inventory card ended in four identical full-width grey boxes, one
of which deleted the item.

Every icon-only control now carries a name. Where there is room for a word it
gets a visible one in a `.btn-lbl`, hidden again above tablet width so the
desktop row keeps its compact icons; where a word would swallow the control —
the little `×` on a gallery thumbnail — it gets an `aria-label`, read aloud and
surfaced on long-press but invisible to the layout. Fourteen controls were
given accessible names. The test parses `smart.js` for `<button>` elements
whose content reduces to nothing after emoji and `${sic(...)}` are removed, so
the next one fails the build rather than shipping.

Touch targets went with it: `.btn.tiny` was exempted at 36px to stay visually
small, and it is the single most common control a seller touches — Edit,
Details, Approve & send, Download. The exemption is withdrawn; nothing a finger
has to hit is under 40px. Eight more classes were found rendering below 11px
and raised.

### Eleven columns, on a device that has no room for eleven columns

The table-to-card conversion already existed. Three things were wrong with it.

The breakpoint sat at 760px, just under an iPad held upright (768px), so a
tablet got the full eleven-column table squeezed into 768px and scrolling
sideways inside its own box — the worst of both layouts. Eleven columns want a
thousand pixels; the cutoff moved to **900px**.

Column headings have two jobs that pull apart. In a narrow table column they
get abbreviated — DOS, MOQ, DOQ — and on a phone the same heading becomes a
full-width label where "DOS" is a word from our side of the screen, explained
by a tooltip that needs a mouse. `data-card-label` lets a column keep its short
name in the table and say what it means in the card: *Days left*, *Smallest
order*, *Order this many*, *Used each day*, *Delivery takes*, *Reorder at*.

And eleven fields stacked vertically is a screen and a half per item. Five
answer "have I got enough, and who do I ring"; the other six are the arithmetic
behind them, marked `data-card-hide` and folded behind a per-row toggle. Status
moved from the eleventh line to the first (`data-card-first`), because whether
an item is fine or short is the one thing nobody should have to scroll for.
The inventory screen went **8,686px → 6,306px** on a phone, and the module is
now readable at 390px, 768px and 1440px.

### One list, not a list and a widget

The seller's own tasks sat below a hairline rule, under a standing
"Add your own task…" input, which made the Today card read as two things
stacked: a digest, and then a little to-do app. They are the same kind of
thing — work to do this morning — and the distinction between "what the
software worked out" and "what you wrote down" is one only the software cares
about. The divider is gone, the rows share the same rhythm and hover, the
headline counts both, and adding one is a quiet last line of the list that
becomes an input when someone means it (Escape or leaving it blank folds it
back; adding one keeps it open and focused, because morning tasks arrive in
threes).

### What a phone screen can actually hold

The Approval panel is a 340px column beside the workspace, where it costs no
vertical space and rightly shows everything. Stacked under a phone screen the
same panel measured **2,261px — nine cards, 35% of the entire Home screen** —
below four groups of tiles, past where anybody scrolls. On a phone it now
arrives shut, showing the one number that matters ("8 waiting"), and opens on a
tap. Nothing is hidden: the count *is* the honest summary. Home went
**6,573px → 4,389px**, from 7.8 phone screens to 5.2.

The header is only announced as a button at the width where it is one, via
`matchMedia`, and the History and Refresh buttons that live in the same row
still work rather than toggling the panel.

### A festival name in a 45px column

A phone gives each calendar day about 45 pixels. "Ganesh Chaturthi" does not
fit, and forcing it to wrap produced `Ganes / h / Chatur / thi`, which reads as
a broken layout rather than as a festival. Below phone width the day keeps its
amber tint — the signal that something is on — and the names move to a strip
under the grid, where there is a whole line to say them in.

That strip is built from the days the grid actually marked, not from
`cal.festivals` directly: a festival whose own date falls in the *next* month
still gets a "starts" mark in this one, and reading the date straight off the
record printed "11 Navratri" under a September calendar when what September has
is the 20th.

### Two tests that were passing for the wrong reason

`test_mobile_css.py` forbade the string `overflow-x: hidden` anywhere in the
stylesheet. That is not the rule. The bug it was written for was
`html, body { overflow-x: hidden }`, which promotes the document to a scroll
container one viewport tall and clips every page at the fold; on a *bounded*
box — a popup, a scrolling table — the same declaration is correct, and
`.modal` depends on it. The check passed for months only because the file's one
occurrence sat inside a comment the stripper removes, and it failed the moment
a real declaration appeared, having proved nothing in between. It now checks
what it always meant: not on `html`, `body`, `#view` or `.main`.

`test_autoplan.py` asserted that `id="taskBox"` appeared *before* `id="todayBox"`
in the source, encoding the old two-card layout. Tasks are inside the Today
card now, so the check asserts the new structure — task list within the card,
card above the module tiles — which is a stronger statement of the same intent.

## Speed, on the phone that actually matters

Measured in a 390px Chromium at 4× CPU throttle on a 1.5 Mbps connection — a
mid-range Android on Indian 4G, which is the device that decides the 75th
percentile, not the laptop this was built on.

| | before | after |
|---|---|---|
| login screen visible | behind ~1 MB of blocking JS | **1.5 s** |
| home painted after login | — | **1.0 s** |
| opening a module | skeleton + full fetch, every time | **0.2–0.4 s** |
| reload, back to the same screen | went to Home | **0.07 s** |

**Plotly was the whole problem.** `smart.html` loaded the charting library —
about 3.5 MB — from a CDN in `<head>`, with no `defer`. Every page view waited
for it before painting anything, including the login screen, which has no chart
on it, and the eleven screens out of fifteen that never draw one. It is now
fetched by `ensurePlotly()` the first time a chart is actually drawn, warmed
during idle time once the app is up, and shared by every chart on a screen
through one promise. A chart whose screen closed mid-download is not drawn into
a node that has gone.

**Every module now paints from cache.** `openCached()` existed but only three
screens used it; the other twelve showed a skeleton and re-fetched on every
single open, which is what "the app resets every time I open it" actually was.
All thirteen data screens now paint their last known view immediately, then
revalidate and repaint only if something moved — scroll position included.

**And the app knows where it is.** Opening a module writes `#/module/<id>`, so
a reload, a pull-to-refresh or an iOS tab discard comes back to the screen the
seller was on, and Back goes Home rather than out of the app.

**The bug the throttled walkthrough found, which no unit test would have:** a
module fetch takes a moment and a seller does not wait. Open Suppliers, tap
Home before it lands, and the reply painted Suppliers back over the home page —
the app undoing the tap. Every await in `openCached`, `goHome` and
`renderSocial` now checks it is still the current screen before painting. The
data is still cached; it is just not drawn.

Remaining, in order of what is left to gain: brotli instead of gzip on
`smart.js` (141 KB → about 100 KB — needs `brotli` in requirements and
precompressed files, deliberately not shipped untested); and splitting `smart.js` itself, which is
the only thing that reduces parse and compile time rather than transfer time.

## Server-side performance

The home screen used to take about half a second of server work before it drew
anything, and it got worse as an account's history grew. Four changes, in order
of how much they mattered:

1. **`market_basket_pairs` was the single slowest call in the app** (~143 ms on
   90 days of data) because it built its baskets with a `groupby(...).apply()`
   running a Python callable per order, then walked every ordered pair twice.
   It now de-duplicates `(order, item)` vectorised, drops single-line orders
   before the loop, and counts each unordered pair once with
   `itertools.combinations`. Same output, byte for byte — **143 ms → 14 ms**.
2. **`at_risk_customers` profiled every at-risk customer and then threw all but
   `limit` away**, finding each one's rows with a full-frame scan and their RFM
   row with a linear search. It now ranks by spend first, profiles only the
   survivors, slices them from one `groupby`, and looks rows up in a dict.
3. **The same work was being done twice per page.** `/api/smart/state` and
   `/api/today` each loaded the dataset and each ran the at-risk pass.
   `analytics.at_risk_cached()` computes one pool per account per data version
   and every caller slices it to its own limit.
4. **`backend/core/cache.py`** — a small in-process cache keyed on a
   *fingerprint of the account's data* (dataset row counts, `updated_at`, order
   count), not on a timer. Uploads, orders, product edits and channel toggles
   change the fingerprint or call `cache.clear(email)`, so a seller never waits
   out a TTL to see their own change. Loaded dataframes are cached the same
   way, which matters most on Supabase where every load is a download plus a
   decrypt plus a parse.

Measured on 2,615 rows / 60 customers:

| | before | after (cold) | after (warm) |
|---|---|---|---|
| `GET /api/smart/state` | 348 ms | 58 ms | 5 ms |
| `GET /api/today` | 184 ms | 7 ms | 3 ms |
| whole home screen | ~530 ms | — | 15 ms |

On the client: uploaded media is served with `FileResponse` (streamed, not read
into memory) plus an immutable cache header and ETag/304, so a storefront stops
re-downloading its own photos; picking a size repaints one column instead of
re-rendering the whole page; and the app's home screen fires its independent
reads together rather than in sequence.

## Security & trust

**Passwords.** Salted PBKDF2-HMAC-SHA256 at **600,000 iterations**, the current
OWASP minimum. It was 100,000 — the 2017 figure, six times too cheap against a
2026 GPU. The cost is written into the stored string (`pbkdf2$600000$salt$hash`)
rather than being a constant in the code, which is the thing that makes it
raisable at all: with a constant, raising it verifies the new cost against a
digest computed at the old one and silently rejects every correct password.
Rows in either older format — `pbkdf2$salt$hash`, and bare plaintext from the
first version — still verify, and are rewritten at the current cost on the next
successful login.

**Login is throttled** (`backend/core/loginguard.py`). It accepted unlimited
attempts, which is how small SaaS accounts are actually taken: not by cracking a
hash, but by replaying a leaked email/password list. Failures are counted **per
account** as well as per address — per-address alone is what everyone writes
first and is sidestepped for free by spreading guesses over a botnet. The delay
grows 1s, 2s, 4s, 8s, then the attempt is refused for fifteen minutes. Never a
permanent lock: that is a free denial-of-service against anyone whose email
address is known. A throttled attempt returns the same "Invalid credentials" as
a wrong password, so none of it can be used to work out which addresses exist.

**Sessions** are 256-bit random tokens (`secrets.token_urlsafe(32)`), stored as
a SHA-256 hash so a database read does not hand over live sessions, expiring in
30 days. `auth.start_session()` is the single place they are minted, so Google
sign-in produces exactly the same session as a password — not a parallel one
with its own expiry and revocation bugs.

**Third-party credentials** — seller SMTP passwords, Instagram access tokens,
commerce API keys — are Fernet-encrypted (AES-128-CBC + HMAC) with
`CS_SECRET_KEY` and never returned by any endpoint. The Instagram token moved
here from plain account state in the same change: that token *is* the account,
and anyone holding it can post as the seller.

**Known gap, stated rather than hidden.** The session token is held in the
browser's `localStorage`, which OWASP is now explicit about: any XSS in the
origin reads it. The fix is an `HttpOnly; Secure; SameSite=Lax` cookie with the
`__Host-` prefix, and it touches every `fetch` in the app plus CSRF handling on
every write — worth doing before this holds anyone's payment data, not worth
doing half-way. Login throttling is also in-process memory, so with more than
one instance the effective limit multiplies by the instance count; the honest
fix is the same counters in Supabase or Redis, deliberately not built while one
instance is what runs.

**Also:** signup asks for the password twice on both the landing page and the
in-app modal, and uploaded data lives in the account's own server-side storage.

## Sign in with Google

`backend/core/google_auth.py`. A seller who has just found this app is asked,
before they see anything, to invent a password and remember it. Most Indian D2C
sellers are on Gmail already, so "Continue with Google" removes the highest-
friction moment in the product. The password login stays — an account reachable
only through a third party is an account the seller loses when that third party
decides they are a bot.

**Verification is local and depends on no library.** Google publishes its
signing keys; the ID token's signature is checked against them with
`cryptography`, which is already a dependency. Checked, in order: the header
names RS256 and a key id we can find (never `none`, never an algorithm the
token itself gets to choose); the signature; `iss`; **`aud` is our client id**;
`exp`/`iat` within 60 seconds of skew; `email_verified`; and the `nonce` we
issued. The audience check is the one that matters — a token minted for any
other Google app is a perfectly valid Google-signed JWT, and without it anyone
running any Google OAuth app can sign in as anyone.

**Account linking, and the attack it avoids.** An existing account is joined to
a Google identity only when both sides are proven. Joining on a matching email
alone is pre-account hijacking: an attacker registers `victim@gmail.com` with a
password they choose, waits, and inherits the account the moment the real owner
signs in with Google — while keeping the password. That is CVE-2026-53516
(Better Auth, CVSS 8.3, May 2026), and it is the default behaviour of a
surprising amount of shipped code. Here the seller is asked for the existing
account's password once, and the two are joined only then.

Set `GOOGLE_CLIENT_ID` to switch it on; the button is hidden without it, so a
deployment that has not configured one shows no dead control. Google's OAuth
verification is **not required** for the `email`/`profile`/`openid` scopes this
uses — no 100-user cap, no unverified-app warning. Brand verification (a logo
on the consent screen) is separate, automated, and needs a custom domain, since
`*.onrender.com` cannot be verified in Search Console.

## The Home screen explains itself

A seller who signs up used to see fifteen app tiles, a task box and no sentence
anywhere saying what this thing is. The setup card tells them the *next step*,
which is useless if you do not yet know what you are setting up — and people
who do not understand a tool in the first thirty seconds do not come back to it
on day two.

`guideCard()` is one short panel at the top: what it does, what it needs from
them, what it does on its own. Three steps, the first two ticking themselves
off once sales data is in. It dismisses to a "How this works" button in the
header and stays dismissed. No carousel, no tour, nothing to click through
before the app can be used.

## Growth features

- **Sample café demo** (`POST /api/demo`): one click loads 90 days of realistic
  pre-mapped transactions (data/sample_transactions.csv) so visitors see full value
  before uploading anything.
- **Blurred previews**: guests can open the AI Analyst and Chatbot pages and see a
  blurred sample of the output with a "Log in free to unlock" overlay.
- **Pricing feedback** (`POST /api/feedback`): every pricing-modal item has a
  one-tap "Would you pay this? 👍/👎" logged to data/feedback.csv — review weekly;
  this is the GTM pricing-validation dataset.

## Run

```bash
pip install -r requirements.txt
export OPENAI_API_KEY=sk-...        # Windows: set OPENAI_API_KEY=sk-...
uvicorn backend.main:app --reload
```

Open http://localhost:8000 — upload a transactions CSV, confirm the mapping,
and explore. Log in (demo@cafex.com / demo123, or add rows to data/user.csv)
to use Analyst AI and the Chatbot.

## Deploy (Render)

Build command: `pip install -r requirements.txt`
Start command: `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
Set `OPENAI_API_KEY` in the environment settings.

## What's new (v16.1)

**Mobile & tablet friendly.** The workspace (`/smart`) uses a bottom tab bar and
sheet-style dialogs below 900px, and tables/charts/KPIs reflow down to phone widths.

**Position Strategy** (`/smart` → "Position Strategy", login required). Detects
the café's current position from its reviews (reuses the Positioning engine),
shows pros/cons of the current vs a chosen target position, lists what stays the
same ("keep these"), and generates a phased checklist to move A→B. The position
and every ticked checkbox are saved to the account (`data/user_data/`) so the
owner resumes where they left off, on any device.

**Smart CafeX** (`/smart`) — an Odoo-style workspace on the same backend:
- Module tiles: Sales Analytics, Review Analytics, Complaint Analysis,
  Position Strategy + AI.
- Separate **Sales** and **Review** uploads (multiple files, with a mapping
  step). Uploaded data is saved to the account and reused until "Update".
- A per-account **task list**.
- A right-hand **Approval panel** of actionable insights. **Approve** executes
  the action (today: downloads the ready Excel — win-back list + messages, menu
  combos, positioning/complaint action plans — and adds a task). **Dismiss**
  hides it. **Details** opens the relevant module.

New backend modules: `core/user_store.py` (per-account persistence),
`core/position_strategy.py`, `core/smart.py`. New endpoints live under
`/api/position-strategy/*` and `/api/smart/*`. A numpy→JSON encoder is
registered in `main.py` so analytics/RFM responses serialize on any FastAPI
version (a fresh unpinned `pip install` pulls a newer FastAPI that would
otherwise 500 on the forecast series).

### Desktop app (.exe)?
Yes — this can be packaged as a Windows `.exe`. It's a normal FastAPI app, so
the practical route is **PyInstaller** (bundle `uvicorn` + the app into one
executable) paired with **pywebview** (a native window) or just auto-opening
the browser at `127.0.0.1`. Expect a large binary (~150–250 MB, because pandas
+ matplotlib + reportlab ship inside), and you'd point `CAFEX_DATA_DIR` at a
per-user writable folder (e.g. `%LOCALAPPDATA%\CafeX`) and set `OPENAI_API_KEY`
locally. Alternatives: **Tauri/Electron** wrapping the web UI, or **Docker**
for a self-contained server. Not built here — this note answers the question
only.

## Supabase backend (accounts, sessions & per-user data)

The backend can store everything in **Supabase** instead of local files, so
logins survive restarts/redeploys and every account's data is tied to its
login. It's controlled entirely by environment variables — with none set, the
app keeps using the original local files (`user.csv`, `state.json`, pickles), so
development is unchanged.

**What moves to Supabase**

| Local (before)              | Supabase (after)                          |
|-----------------------------|-------------------------------------------|
| `data/user.csv`             | `users` table                             |
| in-memory session dict      | `sessions` table (hashed token + expiry)  |
| `data/usage_logs.csv`       | `usage_logs` table                        |
| `state.json` per user       | `user_state` table (jsonb)                |
| `df_*.pkl` per user         | `user-datasets` Storage bucket (encrypted)|
| `data/purchases.csv`        | `purchases` table                         |
| `data/feedback.csv`         | `feedback` table                          |

Passwords stay pbkdf2-hashed; session tokens are stored only as a SHA-256 hash;
the uploaded Sales/Review tables are Fernet-encrypted before upload (on top of
Supabase's own at-rest encryption).

**Setup**

1. Create a Supabase project. In the SQL editor, run `supabase/schema.sql`.
2. Confirm a **private** Storage bucket named `user-datasets` exists
   (the schema creates it; if not, make it under Storage → New bucket).
3. Set env vars (see `.env.example`): `SUPABASE_URL`, `SUPABASE_SECRET_KEY`,
   and `CS_SECRET_KEY` (generate a stable Fernet key).
4. Migrate existing data (optional, one-time):

   ```bash
   pip install -r requirements.txt
   python -m scripts.migrate_to_supabase
   ```

**Add vs Replace on re-upload**

In Smart CafeX, once Sales/Review data is saved, the data card shows
**➕ Add records** alongside **↻ Update**. Re-uploading asks whether to *add*
the new rows to what's saved or *replace* everything; the choice is sent to
`POST /api/smart/map` as `mode: "append" | "replace"`.


## Interface: iOS design language

The whole workspace was rebuilt on an iOS-style system and **Classic mode was removed**.
There is one interface at `/smart`; `/app` permanently redirects to it.

- `Smart CafeX/ios.css` loads after `smart.css` and owns every theme token (colour, radius,
  shadow, font), so all modules share one palette. Light is a grouped-grey ground with white
  cards; dark is near-black with `#1c1c1e` cards. Contrast targets are unchanged and are
  asserted by `scripts/test_gate1_and_ux.py`.
- Translucent navigation bar, large titles, app-icon module tiles, inset-grouped cards.
- Dialogs are sheets: they rise from the bottom on a phone. A three-tab bar (Home, Approvals,
  Account) replaces the crowded header on phones.
- Approvals and Account are pages (`#/module/approvals`, `#/module/account/<section>`), not a
  side column and a popup. Both paint the last saved copy at once and refresh behind it.
  Approvals opens as a deck: right approves, left passes, Later puts a card at the back.
  Anything that emails a supplier, messages customers or answers for a whole week asks first.
  The list, with Approve all, is one tap away and is remembered (`cx_ap_view`).
- Motion is short and springy, and collapses to a plain fade under `prefers-reduced-motion`.
