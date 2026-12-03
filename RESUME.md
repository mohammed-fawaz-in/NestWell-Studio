# Using this project on your resume

Read the last section before you put anything on a CV. Every claim below has to survive an interview question.

## Project line

**Interior Design Studio Platform** (Python, Flask, SQLAlchemy, SQLite/PostgreSQL, JavaScript) | GitHub: `github.com/mohammed-fawaz-in/<repo>` | Live demo: `<your link>`

## Bullets (pick 3 or 4)

- Built a full-stack web platform for an interior design studio with a Flask REST backend, relational database (25 tables) and a responsive, accessible front end in vanilla JavaScript, with light and dark themes.
- Designed a booking system that prevents double bookings at the database level (partial unique index plus transaction handling) and returns clear conflict errors, with a status history for every booking.
- Implemented authentication and role-based access control for four roles (customer, staff, admin, super admin): hashed passwords, CSRF protection, rate limiting, login lockout, single-use expiring reset tokens and validated image uploads.
- Developed an admin dashboard with Chart.js analytics, booking and enquiry management, CSV export, content management for portfolio and services, and a configurable budget estimator.
- Exposed 100+ routes and JSON API endpoints with a consistent response format, and wrote 70 automated pytest tests covering auth, permissions, bookings and uploads.

Numbers you can check yourself: tables with `flask --app run shell`, tests with `pytest --collect-only -q`, routes with `flask --app run routes`.

## Skills line for the resume

Python, Flask, SQLAlchemy, REST APIs, SQL (SQLite/PostgreSQL), JavaScript (ES6), HTML5, CSS3, Chart.js, pytest, Git/GitHub, authentication and RBAC, web security basics (CSRF, XSS, rate limiting)

## Interview talking points (be able to explain each)

1. **Double booking.** Two people click the same slot at once. A check before saving is not enough, so there is also a unique index on active appointments. The second request fails with a conflict and gets a friendly message.
2. **Why guests don't need an account.** Enquiries and bookings work without signing up, and guests look their booking up with a reference plus email. One error message for both wrong reference and wrong email, so references can't be guessed.
3. **Security choices.** Passwords are hashed, never stored. Forms carry CSRF tokens. Output is escaped. Uploads are re-encoded so hidden data and fake file types don't get through. Customers get 404 (not 403) for other people's records.
4. **Roles.** Staff, admin and super admin see different things, enforced on the server, not just hidden in the UI.
5. **What you would improve.** Rate limiting is per process (use Redis for several workers), inbound email isn't read back into the inbox, and the sample content must be replaced with real work.

## Before you list it

1. Run it, run `pytest`, and fix anything that fails. Only claim the test count once they pass on your machine.
2. Deploy it (see README) and put the live link on the CV.
3. Replace sample photos and text with your own work, or say clearly in the repo that it is demo content.
4. Read through the code until you can explain each part above in your own words. Tell interviewers honestly how you built it, including any AI help. Being able to explain it matters more than who typed it.
5. Your existing resume lists an *Interior Design Software* project built in PHP and MySQL. This Flask project is a different build, so add it as its own entry or replace that one. Don't mix the two tech stacks in one description.
