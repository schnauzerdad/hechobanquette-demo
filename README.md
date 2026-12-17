# Banquette

Reservations for a small restaurant group, on its own website and its own server. No per-cover fees, and the guest list belongs to the group. ("Banquette" is a placeholder name.)

Needs Python 3.9 or later. Nothing else to install.

## Try it

```bash
python3 server.py --demo
```

| Page | Address |
|---|---|
| Example group website with the widget on it | http://localhost:4311 |
| Hosted booking page | http://localhost:4310/book |
| Staff dashboard | http://localhost:4310/staff |

The staff password is created on first run and saved as `STAFF_PASSWORD` in `.env`. Demo mode uses its own database (`data/demo.db`) with invented guests, and never sends email.

## Online demo

`docs/` holds a version for GitHub Pages that runs entirely in the browser: no server, no real reservations, no email. `demo/backend.js` stands in for the server and keeps each visitor's bookings in their own browser. After changing the restaurants or anything in `public/`, rebuild it:

```bash
python3 build_demo.py
```

Table layouts and booking limits are sample values. The restaurants' details come from public listings.

## Add booking to an existing website

```html
<script src="https://reserve.example.com/widget.js" defer></script>
<table-booking></table-booking>
```

Then add the website's address to `allowed_origins` in `config/restaurants.json` and restart. The **Add to website** page in the staff dashboard writes this code for you with a live preview.

| Attribute | What it does |
|---|---|
| `restaurant="orale-jersey-city"` | One restaurant instead of all of them |
| `mode="button"` `label="Book"` | A button that opens the form in a dialog |
| `accent="#17567A"` | One color, instead of each restaurant's own |
| `radius="0"` | Corner roundness in pixels |
| `theme="dark"` | For dark pages |
| `date="2027-02-14"` `party="4"` | Starting choices |

- For lettered headings, set `--booking-heading-font` (and `--booking-heading-weight`, `--booking-heading-spacing`, `--booking-heading-case`) on `table-booking` in your CSS.
- The widget uses your page's font. Its styles are isolated, so it can't affect the rest of the page.
- Open a button-mode widget from your own link: `document.querySelector("table-booking").open()`
- Count bookings in analytics: listen for the `tablebooked` event. It carries restaurant, date, time and party, with no guest details.
- If the site has a Content-Security-Policy, allow the reservation server in `script-src` and `connect-src`.
- If the site builder blocks scripts, use the iframe code from **Add to website**, or link to `/book?restaurant=orale-jersey-city`.

## Set up the restaurants

Edit `config/restaurants.json`, then restart. The server refuses to start and says why if something doesn't add up.

| Setting | Meaning |
|---|---|
| `hours` | First and last seating for each service. Last seating must be before midnight |
| `turn_minutes` | How long a party keeps a table. `"4": 120` means up to 4 people get 120 minutes |
| `max_covers_per_slot` | Most guests who can start in one time slot, to protect the kitchen |
| `tables`, `combinations` | Seats for each table, and which can be joined for bigger parties |
| `max_party_online` | Larger parties are asked to call |
| `min_notice_minutes`, `booking_window_days` | How late and how early guests can book |

One-off closures are set in the dashboard.

## Sign in with Google or Apple

Guests can press **Continue with Google** or **Continue with Apple** (the account they use for iCloud) to fill in their name and email. It's optional, and phone is still typed. The server reads the name and confirmed email once and stores no password, token or account. Each button appears once its settings are in `.env` and the server has restarted.

**Google:** in the [Google Cloud console](https://console.cloud.google.com/), set up the OAuth consent screen with the scopes `openid`, `email` and `profile`, then create an OAuth client of type *Web application*.
- Redirect address: `https://reserve.example.com/auth/google/callback`. To try it locally, also add `http://localhost:4310/auth/google/callback`.
- Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.

**Apple:** needs a paid Apple Developer membership and a public https address. In [Certificates, Identifiers & Profiles](https://developer.apple.com/account/resources), create an App ID with Sign in with Apple, a Services ID, and a Sign in with Apple key.
- Return address on the Services ID: `https://reserve.example.com/auth/apple/callback`.
- Set `APPLE_CLIENT_ID` (the Services ID), `APPLE_TEAM_ID`, `APPLE_KEY_ID` and `APPLE_KEY_FILE` (the downloaded `.p8` file). Keep that file in `data/`, readable by the server, and never commit it.
- Guests may hide their email. Register the `MAIL_FROM` address with Apple's private email relay, or confirmations to those guests won't arrive.
- Apple shares a guest's name only the first time. After that the form uses the name from their last reservation.

## Go live

1. Put the server behind HTTPS, for example with Caddy or your host's proxy. A `Dockerfile` is included. Keep `/app/data` on a permanent volume.
2. Copy `.env.example` to `.env`. Set `PUBLIC_URL`, `STAFF_PASSWORD`, the `SMTP_` values and `MAIL_FROM`. Set `TRUST_PROXY=1` if a proxy is in front.
3. Back up `data/banquette.db` with `sqlite3 data/banquette.db ".backup backup.db"`.

Run one copy of the server. SQLite is comfortable at this size but isn't meant for several servers sharing one file.

## Not included

Card holds and deposits, text messages, separate staff logins or roles, editing tables and hours in the dashboard, and syncing with a point-of-sale system.

## Tests

```bash
python3 -m unittest discover -s tests
```
