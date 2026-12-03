# Interior studio website

A full-stack site for an interior design studio: public pages, customer accounts, guest enquiries and bookings, and an admin panel. Flask + SQLAlchemy on the back, plain HTML/CSS/JS on the front (no framework), Chart.js for the admin charts.

> **Status, read this first.** This was written in an environment that had no network, so the Flask extensions (Flask-SQLAlchemy, Flask-Login, Flask-WTF, ...) could not be installed. Python files compile, all templates parse, all JavaScript passes a syntax check, and the placeholder image generator was run. **The app itself and the test suite have never been executed.** Expect to fix a few small things on the first run. Start with `pytest`, it will point at them quickly.

## Quick start

```bash
python -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                  # then set ADMIN_EMAIL / ADMIN_PASSWORD at least
flask --app run init-db                               # creates tables + roles
flask --app run create-admin                          # first Super Admin (reads ADMIN_* from .env, or prompts)
flask --app run seed                                  # optional: sample content + stock photos (needs internet)
python run.py                                         # http://127.0.0.1:5000
```

Admin panel: `/admin/login`. Customers sign in at `/login`. The two doors are separate on purpose, a customer password does nothing at the admin door and the other way round.

Run the tests with `pytest`. Old seed with fake testimonials? `flask --app run clear-samples` removes them.

Using this on a CV? See `RESUME.md`.

## What is where

| Area | Files |
|---|---|
| App factory, security headers, error pages | `app/__init__.py` |
| Models (25 tables) | `app/models/` |
| Business logic (bookings, email, notifications, uploads, estimator) | `app/services/` |
| Routes and JSON API | `app/routes/` (`public`, `auth`, `bookings`, `messages`, `customer`, `admin`, `admin_content`) |
| Templates | `app/templates/{public,auth,customer,admin}` |
| CSS | `app/static/css/` (`tokens.css` holds all design tokens) |
| JS | `app/static/js/` (`api.js`, `ui.js`, `main.js`, `shell.js`, then one file per page in `pages/`) |
| Tests | `tests/` |

Tables beyond the ones named in the brief include `project_materials`, `project_categories` (many-to-many), `inspiration_items`, `faqs`, `team_members`, `pricing_rules` and `booking_change_requests`.

## Roles

| Role | Can do |
|---|---|
| Staff | Bookings and messages (view, reply, confirm, reschedule, assign, notes, CSV export) |
| Admin | Everything staff can, plus customers, all content, estimator pricing, settings, activity log |
| Super Admin | Everything, plus creating staff and changing roles |
| Customer | Own bookings, own conversations, saved projects, profile |

Customers only ever reach their own data. A booking or conversation that isn't theirs returns 404, not 403, so ids can't be probed.

## How the main flows work

**Guest enquiry.** `POST /api/enquiries` needs only an email and a message. It creates a conversation with an `ENQ-XXXXXXXX` reference, alerts staff, and sends an acknowledgement if SMTP is configured. Staff reply from the admin inbox and the reply goes out by email. Guests reply to that email normally. **Inbound email is not read back into the system**, so the guest's second message reaches whoever owns the studio's mailbox, not the inbox in the admin panel. Registered customers get a proper in-app thread.

**Booking.** Pick service, date, slot, details. The server re-checks the window, the slot list and availability. Double booking is prevented twice: a check before insert, and a partial unique index on `appointments (slot_date, slot_time) WHERE is_active` so two simultaneous requests can't both win. Cancelled/rejected bookings release their slot. Guests get a `BK-XXXXXXXX` reference and can look it up with reference + email at `/track`.

**Email.** With `MAIL_SERVER` empty nothing is sent and the app says so (the admin reply toast reads "saved but NOT emailed", responses carry `not_configured`). In development the email bodies, including reset links, are printed to the console. Changing a customer's email is refused outright until SMTP exists, because it needs a verification link.

## Configuration

See `.env.example`. The ones that matter:

- `SECRET_KEY` is required in production (the app refuses to start without it).
- `APP_BASE_URL` should be set in production so links in emails don't depend on the incoming Host header.
- `DATABASE_URL` for PostgreSQL, e.g. `postgresql://user:pass@host/db`. SQLite is the default.
- `TRUST_PROXY=1` when behind nginx or a platform proxy, so client IPs (rate limiting, logs) are right.
- Everything customer-facing (name, contact details, hours, social links, map, booking slot times, closed weekdays, hero text) lives in **Admin → Settings**.

## Migrations

`init-db` uses `create_all`, which is fine to get going. For anything you will keep, use Flask-Migrate:

```bash
flask --app run db init
flask --app run db migrate -m "initial"
flask --app run db upgrade
```

I couldn't generate the initial migration here (Flask-Migrate wasn't installable), so `migrations/` is empty until you run the above. Check the generated file once: the partial unique index on `appointments` should appear in it.

## Production checklist

- `APP_ENV=production`, a real `SECRET_KEY`, HTTPS (cookies are marked secure in production).
- `gunicorn run:app`, behind a reverse proxy; serve `app/static/uploads` from the proxy if you like.
- Configure SMTP and `APP_BASE_URL`.
- Run `flask --app run purge-deleted` on a schedule. Deleted enquiries are soft-deleted and kept for 90 days first.
- Replace seed content (see below).

## Known limits

- **Rate limiting is in memory, per process.** Fine for one worker. With several gunicorn workers each counts separately; swap in Redis (or Flask-Limiter) if you need exact limits. Logins also lock an account for 15 minutes after 5 bad passwords, which is stored in the database and works across workers.
- **Seed content is placeholder.** Sample photos are free Pexels stock (see `PHOTO_CREDITS.md`), downloaded onto your machine by `seed`; if you're offline they fall back to illustrations drawn with Pillow. Already seeded? Run `flask --app run use-photos` to swap them in. The sample before/after slider is just a dimmed copy of the same photo, so replace it too. The team has no photos on purpose. The seed no longer creates testimonials or team members at all, because invented quotes and staff are worse than an empty section. Both sections stay hidden until you add real ones in the admin panel.
- Portfolio and inspiration grids are rendered by JavaScript from the API. Without JS they stay empty (the rest of the site works).
- Monthly dashboard charts bucket rows in Python rather than SQL so the same code runs on SQLite and PostgreSQL. Fine for thousands of rows, not millions.
- Uploaded images are re-encoded (EXIF stripped), capped at 2200px and 6 MB, and given random names. There's no virus scanning.
- Notifications are in-app plus email; there's no push or SMS.
- Third-party scripts load from CDNs (GSAP, Lucide, Chart.js, Google Fonts). If they're blocked the site still works, just without animation, icons or charts.

## API

Everything returns `{"ok": true, "data": ...}` or `{"ok": false, "error": "...", "errors": {field: message}}`. Status codes: 201 created, 401 not signed in, 403 wrong role, 404 not found (also for other people's data), 409 conflict (slot taken), 422 validation, 429 rate limited. State-changing calls need the `X-CSRFToken` header, which the bundled JS adds from the page's meta tag.

The endpoint groups in the brief all exist (`/api/auth/*`, `/api/projects`, `/api/services`, `/api/enquiries`, `/api/bookings`, `/api/customer/*`, `/api/admin/*`), plus the estimator, inspiration, FAQ, availability and tracking endpoints. `flask --app run routes` lists them all.
