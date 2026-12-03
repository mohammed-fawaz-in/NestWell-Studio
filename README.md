# NestWell Studio

A full-stack website and booking platform for an interior design studio. Visitors browse the portfolio, send enquiries and book consultations without needing an account. Customers get a dashboard, and the studio team manages everything from an admin panel.

Built with **Flask, SQLAlchemy and vanilla JavaScript** (no front-end framework).

## Screenshots

![Home page](screenshots/home.png)

![Admin dashboard](screenshots/admin.png)

![Mobile view](screenshots/mobile.png)

## Features

**Public website**
- Home, about, services, portfolio with project detail pages, inspiration gallery, FAQ and contact
- Before/after image slider and a budget estimator driven by admin-editable pricing
- Light and dark theme, WhatsApp chat button, fully responsive layout
- Guest enquiries with no account needed

**Bookings**
- Pick a service, date and time slot, with a live availability calendar
- Double booking is blocked in two places: a check before saving, and a unique database index
- Status history for every booking (pending, confirmed, rescheduled, cancelled, completed)
- Guests can track a booking with a reference plus email

**Customer accounts**
- Register, log in, verify email, reset password
- Dashboard with bookings, messages, saved projects, notifications and profile

**Admin panel** (`/admin`)
- Four roles: customer, staff, admin and super admin, enforced on the server
- Dashboard with Chart.js analytics, booking and enquiry management, CSV export
- Manage portfolio, services, FAQs, categories, inspiration, pricing rules and site settings
- Activity log of admin actions

**Security**
- Hashed passwords, login lockout, single-use expiring reset tokens
- CSRF protection, output escaping, strict Content-Security-Policy
- Rate limiting, honeypot fields, validated and re-encoded image uploads
- Customers get "not found" for other people's records, so ids can't be probed

## Tech stack

| Layer | Tools |
|---|---|
| Backend | Python, Flask, Flask-SQLAlchemy, Flask-Login, Flask-WTF, Flask-Migrate, Flask-Mail |
| Database | SQLite for development, PostgreSQL-ready |
| Frontend | HTML5, CSS3, JavaScript (ES modules), Chart.js, GSAP, Lucide icons |
| Images | Pillow |
| Tests | pytest |

## Run it locally (Windows)

You need Python 3.12 and Git.

```
git clone https://github.com/mohammed-fawaz-in/NestWell-Studio.git
cd NestWell-Studio
py -3.12 -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

Create a file named `.env` in the project folder with these lines (use your own values):

```
APP_ENV=development
SECRET_KEY=any-long-random-text
ADMIN_EMAIL=you@example.com
ADMIN_PASSWORD="choose-a-strong-password-1"
```

Then set up the database and start the site:

```
flask --app run init-db
flask --app run create-admin
flask --app run seed
python run.py
```

Open http://127.0.0.1:5000. The admin panel is at http://127.0.0.1:5000/admin/login.

On Mac or Linux, activate the environment with `source venv/bin/activate` instead.

Run the tests with `pytest`.

## Project structure

```
app/
  models/      database tables
  routes/      pages and JSON API (public, auth, bookings, messages, customer, admin)
  services/    booking rules, email, notifications, uploads, estimator
  utils/       validation, security helpers, responses
  templates/   Jinja pages (public, auth, customer, admin)
  static/      CSS and JavaScript (one script per page)
tests/         pytest suite
config.py      development, production and testing settings
run.py         entry point
```

## Configuration

Settings come from environment variables (see `.env.example`):

- `SECRET_KEY` is required in production
- `APP_BASE_URL` sets the site address used in emails
- `DATABASE_URL` switches to PostgreSQL, for example `postgresql://user:pass@host/db`
- `TRUST_PROXY=1` when running behind a reverse proxy
- `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USERNAME`, `MAIL_PASSWORD` turn on real email. Without them nothing is sent and the app says so.

Studio name, contact details, hours, social links, WhatsApp number and booking slot times are edited in **Admin > Settings**, not in code.

## API

Every endpoint returns `{"ok": true, "data": ...}` or `{"ok": false, "error": "...", "errors": {field: message}}`.
State-changing requests need the `X-CSRFToken` header, which the bundled JavaScript adds.
List all routes with `flask --app run routes`.

## Deployment notes

- Set `APP_ENV=production`, a real `SECRET_KEY` and `APP_BASE_URL`
- Serve with `gunicorn run:app` behind a reverse proxy
- For anything you keep, use migrations: `flask --app run db init`, `db migrate`, `db upgrade`
- Run `flask --app run purge-deleted` on a schedule to clear old deleted enquiries

## Known limits

- Rate limiting is in memory per process. With several workers, use Redis or Flask-Limiter.
- Inbound email is not read back into the system. Studio replies go out by email, and a guest's reply lands in the studio mailbox.
- The sample photos are free Pexels stock images (see `PHOTO_CREDITS.md`), not real projects. Replace them in Admin > Portfolio.
- The sample before/after slider uses a dimmed copy of the same photo.
- The seed adds no testimonials or team members. Add real ones in the admin panel.
- Charts and icons load from CDNs, so they need an internet connection.

## Author

Mohammed Fawaz, Mangalore. [GitHub](https://github.com/mohammed-fawaz-in)