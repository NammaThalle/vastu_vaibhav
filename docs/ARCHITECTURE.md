# Architecture

This document describes how Shree Vastu Vaibhav is put together and why. It reflects the redesign that replaced the original package-based service catalog with a model built around how the business actually bills.

## The business, in data

From the real data (about 40 clients, January to November 2026):

- A job starts with a site inspection, billed at a fixed fee (usually Rs 2,000 or Rs 2,500).
- Most revenue comes from remedies sold in 5ml or 15ml bottles, several of each, from a fixed price list. One remedy covers every place it is used: a Door Blocker on a shutter, the main door or the main gate is the same item, with the place written on the bill line.
- Placement advice (kitchen, toilet, main door, mandir) is billed per item.
- A separate visit installs the remedies, charged case by case.
- Clients pay once or twice, mostly by UPI. Discounts are occasional (BNI or BBB membership, or ad hoc).

The design follows that: a client can have several properties, and everything billable belongs to a property.

## Data model

```
Client ──< Property ──< Visit
                    ──< Charge >── CatalogItem
                    ──< Payment
                    ──< Bill ──< BillLine
                    ──< Quote ──< QuoteLine
Supplier ──< SupplierProduct >── CatalogItem
         ──< SupplierOrder ──< SupplierOrderLine >── SupplierProduct
                           ──< SupplierDelivery
CatalogItem ──< StockAdjustment
User, SyncRun
```

| Table | Purpose |
| --- | --- |
| `clients` | A person: name, phone, how they came to us, notes. |
| `properties` | One job: a flat, house, shop, office, factory or plot. Type, address, Google Drive folder link, the written summary for the consultation report, an optional manual close. |
| `visits` | A site visit with date, purpose and observations. Status `done`, `scheduled` (future date) or `cancelled`. |
| `catalog_items` | What we sell. A remedy is one row per bottle size (5ml or 15ml), or has no size when sold per piece (Surya Pratima, Surya Kiran); a service has no size. Current list price. |
| `charges` | A bill line: description, quantity and unit price copied at the time of sale, or a discount, plus a short note on where it goes (shutter, main door). Optionally linked to a catalog item and a visit. |
| `payments` | Money received, with method, date, reference, and a receipt number unique within the financial year. |
| `bills`, `bill_lines` | A numbered bill: a frozen copy of the property's charges and the amount paid on the day it was issued. Later edits never change it; a new bill is issued instead. |
| `catalog_groups` | Families of catalog items (Devta Balancers, Blockers) for sorting the catalog and pickers. A group with a printed name prints its items on quotes and bills as one line per size and price ("Devta Balancer (5ml) x 21"); the app keeps every item. Bill lines store the name they printed as (`printed_as`) when the bill is issued, so reprints never change. `?detail=true` on a quote or bill PDF prints every item, for installing. The consultation report keeps one line per remedy and place, with its note, and names an item with a code (`catalog_items.code`, a Devta's zone such as E1) by its group's printed name and code: "Devta Balancer E1". |
| `quotes`, `quote_lines` | A numbered quote, with any discount on it. Sent, then approved when the client says yes (`approved_on`), then added to the bill as it is installed, one visit at a time: each visit copies the pieces that went in into `charges`, which point back at their quote line (`charges.quote_line_id`), so what is left is worked out, not stored. The quote's discount is shared in proportion to each visit's value and the last visit takes the rest. Declining keeps it on record. |
| `suppliers`, `supplier_products`, `supplier_product_parts` | Where remedies are bought (the synced supplier, and any other vendor named on a purchase), and each product as the vendor sells it, matched once to what it holds (its parts: one catalog remedy, or each remedy of a set with a count) or marked not for business. |
| `supplier_orders`, `supplier_order_lines`, `supplier_deliveries` | A purchase: synced, pasted or typed in by hand. Product lines, plus money lines typed discount (lowers cost), charge (adds to cost) or payment (eWallet, an advance: how it was paid, no effect on cost). Deliveries and returns for synced orders; received once every delivery has shipped. |
| `stock_adjustments` | Stock counts (set the number on a date) and corrections (add, remove). |
| `sync_runs` | Each supplier sync, for the status line and to stop two at once. |
| `users` | Sign-in accounts. The first account is the admin; only the admin can add or block users. |

Rules the database enforces:

- Money is stored as whole rupees in integer columns.
- Foreign keys are on (`PRAGMA foreign_keys=ON` on every connection) and use `RESTRICT`, so nothing with history can be deleted by accident.
- Remedies are 5ml, 15ml or sold per piece; services have no size.
- Receipt, bill and quote numbers are unique per financial year (`R/`, `B/` and `Q/2026-27/0001`). Cancelled documents keep their number, so numbers are never reused.
- Charges and payments are never deleted. They are voided with a reason and stay visible, crossed out.

### Derived, never stored

Balance and status are computed on every request from the rows above (`app/services/ledger.py`):

- **Balance** = charges minus discounts minus payments, ignoring voided rows. A negative balance is an advance.
- **Status** of a property, in order: `closed` if closed by hand; `payment_due` if the balance is positive; `in_progress` if a visit is scheduled; `enquiry` if nothing has been billed; otherwise `closed`.
- A client's status is the most urgent status among their properties.

At this scale (tens of clients, a few hundred rows) computing in Python on each request is instant and removes any chance of stale totals.

## Backend

```
backend/
  app/
    core/        settings, password hashing and tokens, rate limiter
    db/          declarative base with naming convention, sessions
    models/      tables: the single source of truth for the schema
    schemas/     Pydantic request and response models: the API contract
    services/    ledger (balances, status), numbering (financial year, receipts, bills, quotes)
    documents/   PDF templates (Jinja2 + WeasyPrint), logo, amounts in words, UPI QR
    api/         routes only
    cli/         seed, backup, openapi, one-time legacy import
  migrations/    Alembic environment and versions
  seeds/         starting catalog (catalog.toml)
  tests/
```

- **Async SQLAlchemy** for the API; synchronous sessions for CLI commands and Alembic.
- **Naming convention** on the metadata gives every constraint and index a stable name, which lets Alembic autogenerate clean migrations on SQLite.
- **Migrations** are generated with `alembic revision --autogenerate`, reviewed, and contain schema changes only. Seed data is loaded by `python -m app.cli.seed`, which only adds missing catalog items and never overwrites prices.
- **Auth**: OAuth2 password flow, JWT in an HTTP-only cookie (also accepted as a bearer token), 30-day expiry, 5 login attempts per minute per address.

### API

All routes are under `/api/v1` and need a signed-in user, except login.

| Method and path | Purpose |
| --- | --- |
| `GET /home` | Total to collect, collected this month, who owes, upcoming visits |
| `GET, POST /clients` | List with balance and status; create a client with their first property |
| `GET, PATCH /clients/{id}` | Client with properties and summaries; edit |
| `POST /clients/{id}/properties` | Add another property |
| `POST /clients/{id}/merge` | Fold a duplicate client into another |
| `GET, PATCH /properties/{id}` | Full property with visits, charges, payments and summary; edit or close |
| `POST /properties/{id}/visits`, `PATCH /visits/{id}` | Record, schedule or edit a visit |
| `POST /properties/{id}/charges` | Add several lines at once, from the catalog or free text, including discounts |
| `PATCH /charges/{id}`, `POST /charges/{id}/void` | Edit or cancel a line |
| `POST /properties/{id}/payments` | Record a payment and assign the next receipt number |
| `PATCH /payments/{id}`, `POST /payments/{id}/void` | Edit or cancel a payment; the receipt number never changes or gets reused |
| `GET /payments/{id}/receipt.pdf` | Receipt with the amount in words and the balance on that day |
| `POST /properties/{id}/bills`, `GET /bills/{id}/pdf`, `POST /bills/{id}/void` | Issue a numbered bill, download it, cancel it |
| `GET /reports/{name}?from=&to=&format=json\|pdf\|csv` | A report for a period (default: the financial year so far): summary, monthly, sales, receipts, dues, purchases, earnings, stock, home_use |
| `POST /properties/{id}/quotes`, `GET /quotes/{id}/pdf`, `POST /quotes/{id}/approve`, `POST /quotes/{id}/accept`, `POST /quotes/{id}/void` | Make a quote, download it, mark it approved (or take that back), add what was installed on a visit to the bill, decline it (or the rest of it) |
| `GET /properties/{id}/report.pdf` | Consultation report: summary, remedies with where they go, visit observations; no prices |
| `GET /stock`, `POST /stock/counts`, `POST /stock/adjustments`, `DELETE /stock/adjustments/{id}` | Stock, cost and margin per remedy; record a count, a correction or pieces used at home, or take one back |
| `GET /supplier/orders`, `GET, PATCH /supplier/orders/{id}`, `POST /supplier/orders/paste` | Supplier orders; mark received or cancelled; read a pasted order |
| `PATCH /supplier/order-lines/{id}` | Correct a product line's quantity (after a return), or set a money line's type |
| `POST /supplier/purchases` | Record a purchase from another vendor; saved as a received order |
| `GET /supplier/products`, `POST /supplier/products/{id}/match` | Products waiting to be matched; match to a remedy, a set of remedies, a new catalog item, or not for business |
| `POST /supplier/sync` | Admin: fetch supplier orders now |
| `GET, POST /catalog`, `PATCH, DELETE /catalog/{id}` | Price list; add items; change price or hide; delete an item never used |
| `GET /catalog/{id}/usage` | Every client and property an item was charged to, with notes and what each sale earned |
| `GET /users`, `PATCH /users/{id}`, `POST /register` | Admin only after the first account |

OpenAPI docs: `/api/docs`.

## Frontend

A Next.js static export: plain HTML and JavaScript served by Caddy, with no Node server in production.

- `lib/api/schema.d.ts` is generated from the backend's OpenAPI schema; `lib/api/client.ts` wraps `openapi-fetch`, so every request and response is type-checked against the real API.
- `lib/queries.ts` holds the React Query hooks. Any change invalidates all queries, since a single payment moves numbers on several screens.
- Pages: `/` (home), `/clients`, `/clients/new`, `/client?id=`, `/property?id=`, `/catalog`, `/catalog/item?id=`, `/supplier`, `/supplier/order?id=`, `/supplier/match`, `/stock/count`, `/settings`, `/login`. Detail pages use query parameters because a static export cannot generate a page per ID.
- Layout: top navigation on wide screens, bottom tab bar on phones. Forms open in dialogs with large touch targets.

## Documents

PDFs are rendered on the server: Jinja2 fills an HTML template in `app/documents/templates/`, and WeasyPrint lays it out as A4. The API image carries Pango and the Noto Sans font (which has the rupee sign), so output is the same on every machine. The phone gets the PDF through the browser's share sheet, which offers WhatsApp directly; on a Mac it opens for printing.

- Business details, bank account and the optional UPI ID come from `config/app-settings.json`. With a UPI ID set, bills and receipts carry a QR code for the exact balance.
- The logo is `app/documents/assets/logo.jpg`, or an image in the config folder named by `invoice.logoFile`.
- WhatsApp reminders are prefilled `wa.me` links that open the chat with the message written; the user presses send. Automatic sending would need the paid WhatsApp Business API.

## Stock and supplier orders

Stock is derived like balances: last count + bottles received since + added - removed - used at home - billed since (`app/services/stock.py`). A count includes everything dated that day.

A quote is not a sale: nothing is due and no stock moves until it is added to the bill on the installation day. Remedies on approved quotes not yet on the bill are what is needed; `GET /stock` sets them against stock and orders on the way and lists what to order. An advance is an ordinary payment, so it shows as credit until the bill catches up.

Reports (`app/services/reports.py`) are worked out from the same records and never stored. Sales count on the charge date and receipts on the payment date; goods are remedies and everything else is services. Closing stock is valued at the average cost of every purchase up to the date, while earnings on a sale keep the latest-purchase rule. Every report is a table, so one page, one PDF template and one CSV writer serve all of them. See [plans/phase-6-reports.md](plans/phase-6-reports.md).

Pieces taken for use at home are a stock change of their own (kind `home`), not a charge to a made-up client: a sale at zero would show as a loss on every report, count a client and property that do not exist, and mix own use into sales. Home use is valued at the cost on its date, so reports can give it as a separate figure (goods taken for own use) for the accountant.

Cost follows one rule: every purchase is a dated order line, and cost is worked out from those lines, never typed in or stored.

- An order's discount and charge lines are spread over its products in proportion to their amounts. Payment lines change nothing: paying from an advance or the eWallet does not make goods cheaper. The supplier site shows advance payments as "Discount", so the user retypes those lines as payments.
- The cost of an item on a day is its unit cost in the latest purchase ordered on or before that day (cancelled orders left out, orders on the way included). The Catalog shows today's; a sale earns its own price minus the cost on its date (`GET /catalog/{id}/usage`).
- A set (the Golden Line set is four Devta balancers) is matched to the remedies it holds. Buying one adds each bottle to stock, and the set's price is shared equally over its bottles.
- Selling prices need no history of their own: every charge keeps the price it was sold at.
- Purchases from other vendors go through the same tables (`POST /supplier/purchases`), so they add stock and dated costs like synced orders.

Supplier orders come from the supplier's Odoo customer portal (`app/services/supplier/`):

- `parse.py` reads pasted text and portal order pages into plain data and refuses anything where quantity x price is not the amount or the lines do not add up to the total.
- `client.py` signs in with `SUPPLIER_LOGIN` and `SUPPLIER_PASSWORD` from the server's `.env` and fetches the order list and order pages, one request at a time.
- `sync.py` reads orders that are new or still on the way, saves them through `store.py`, and records a `sync_runs` row. A delivery already entered by paste is recognised, so nothing is counted twice.
- Run daily from the host crontab (`python -m app.cli.supplier_sync`); the admin can also start it from the Catalog screen.

## Deployment

```
Phone / MacBook ── VPN ── central Caddy (10.0.50.12, vastu.home, tls internal)
                               │  /api/*            │  everything else
                               ▼                    ▼
                     portress:8010 api      portress:8011 web
                     (FastAPI, Python)      (Caddy serving static files)
                               │
                          /data/vastu.db (SQLite)
```

`deploy/compose.yml` defines:

- `migrate`: runs `alembic upgrade head` and exits; `api` starts only if it succeeds.
- `api`: FastAPI, with a health check on `/api/health`.
- `web`: the static frontend.
- `backup` (on demand): a safe SQLite snapshot, gzipped, keeping the last seven dated ones. Run daily from the host crontab at 00:15 IST. A second job on the host copies the `backups/` and `config/` folders to the NAS at 01:00 IST (30 daily and 12 monthly copies); it never copies the live `data/` file, because a copy taken while the app runs can be half-written, and never `.env`.
- `restore_check` (weekly, Sunday 02:00 IST): unpacks the newest snapshot into a scratch file, runs the database's own integrity and foreign key checks, compares record counts, and writes `restore-check.json` beside the snapshots. The api sees that folder read-only and shows the result under Settings, with a warning on Home if the last backup is over 36 hours old, a restore check failed, or none has run for ten days (`GET /backups/status`).

CI (`.github/workflows/docker-publish.yml`) runs backend tests, `alembic check`, the generated-types check, the frontend typecheck and build, on every pull request and push to `main`. A version tag such as `v1.0.0` runs the same checks and then publishes both images under that version and `latest`. The server pins a version in `VASTU_TAG`.

The move from the old app to this design is planned in [plans/switchover.md](plans/switchover.md).

## Not built yet

- GST fields (GSTIN, HSN and SAC codes, tax lines); the owner has not decided to register.
