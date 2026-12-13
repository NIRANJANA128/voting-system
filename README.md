# SecureVote – Email-Based Online Voting Management System

SecureVote is a full-stack web-based voting management application built with **Python, Flask, MySQL, Bootstrap 5, Chart.js, and SMTP email notifications**.

> **Educational Disclaimer:** SecureVote is an educational internship demonstration project, not a production-ready public election platform. It does not claim to provide independently verified election integrity or cryptographic end-to-end ballot secrecy guarantees.

---

## Key Features

- **Admin Module (`/admin`)**:
  - Secure administrator login (`admins` table with salted Werkzeug password hashing).
  - Create, edit, activate/deactivate, close, and delete elections with start/end datetime windows.
  - Add, edit, and delete candidate profiles with optional party/organization and validated profile photo uploads.
  - Register, search, edit, and toggle eligibility for voters.
  - Dispatch automated HTML + plain-text voting invitation emails to all eligible registered voters.
  - View turnout metrics, email notification audit logs, and **Election Results Dashboard** (published strictly after an election closes) with **Chart.js** visualizations.

- **Voter Module (`/voter`)**:
  - Voter self-registration (`Full Name`, `Voter ID`, `Email Address`, `Phone Number`, `Password`) with duplicate Voter ID and Email prevention.
  - Secure login using Email or Voter ID, supporting invitation deep-link redirects (`?next=...`).
  - Voter dashboard showing Active, Upcoming, and Closed elections plus personal participation receipts.
  - Multi-step voting workflow: Candidate listing -> Confirmation verification screen -> Transactional vote submission -> Unique reference receipt page.

- **Voting Integrity & Confidentiality Design**:
  - **One Vote Per Election**: Enforced at the database level via `UNIQUE KEY uq_one_vote_per_voter_election (election_id, voter_id)` on `vote_receipts` and atomic database transactions (`FOR UPDATE` row locks + rollback on conflict).
  - **Participation vs. Ballot Separation**: Voter participation (`vote_receipts`) is stored separately from confidential ballot records (`votes`, which has no `voter_id` column).
  - **Blind Confirmation Receipts**: Generated reference numbers (`SV-YYYYMMDD-XXXXXXXXXX`) and confirmation emails never include the selected candidate.
  - **Security Controls**: Parameterized SQL queries, CSRF token validation on all state-changing requests, role-based access control (`@voter_required`, `@admin_required`), HTTPOnly/SameSite session cookies, and environment-based secrets.

---

## Project Structure

```text
SecureVote/
├── app/
│   ├── __init__.py              # Flask app factory, CSRF middleware, error handlers
│   ├── config.py                # Environment configuration (.env)
│   ├── db.py                    # MySQL connection, transactions, parameterized helpers
│   ├── security.py              # Password hashing, CSRF, RBAC decorators, validators
│   ├── models/
│   │   ├── admin_model.py
│   │   ├── voter_model.py
│   │   ├── election_model.py
│   │   ├── candidate_model.py
│   │   ├── voting_model.py
│   │   └── notification_model.py
│   ├── services/
│   │   └── email_service.py     # smtplib + EmailMessage invitations & confirmations
│   ├── routes/
│   │   ├── main_routes.py
│   │   ├── voter_routes.py
│   │   └── admin_routes.py
│   ├── static/
│   │   ├── css/style.css
│   │   ├── js/{main.js, voting.js, results_chart.js}
│   │   └── uploads/candidates/
│   └── templates/
│       ├── base.html
│       ├── dashboard_base.html
│       ├── landing.html
│       ├── voter/{register,login,dashboard,candidates,confirm_vote,vote_success,results}.html
│       ├── admin/{login,dashboard,candidates,voters,elections,results}.html
│       └── errors/error.html
├── database/
│   ├── schema.sql               # MySQL 8.0 DDL for all 7 tables
│   └── seed.sql                 # Optional SQL-only sample elections
├── scripts/
│   ├── init_db.py               # Applies schema.sql to MySQL
│   ├── create_admin.py          # Creates or updates an admin account
│   └── seed_sample_data.py      # Seeds sample admin, voters, elections, candidates & closed results
├── tests/
│   ├── conftest.py
│   ├── test_registration.py
│   ├── test_auth.py
│   ├── test_voting.py
│   ├── test_admin_results_email.py
│   └── test_ui_and_crud.py
├── .env.example
├── requirements.txt
└── run.py
```

---

## Setup Instructions

### 1. Create Virtual Environment & Install Dependencies

From the `SecureVote/` directory:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure Environment Variables (`.env`)

Copy `.env.example` to `.env`:

```powershell
Copy-Item .env.example .env
```

Edit `.env` and fill in:
- `SECRET_KEY`: Generate a strong random key via:
  ```powershell
  python -c "import secrets; print(secrets.token_hex(32))"
  ```
- `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`: Your MySQL Server 8.0 credentials.
- `MAIL_*`: Your SMTP credentials (see Section 5 below).

### 3. Initialize the MySQL Database

**Option A — Using MySQL Workbench:**
1. Open MySQL Workbench and connect to your local MySQL 8.0 instance.
2. Open `database/schema.sql` and execute the entire script. This creates `securevote_db` and all 7 tables (`admins`, `voters`, `elections`, `candidates`, `votes`, `vote_receipts`, `notifications`).

**Option B — Using the Python Helper Script:**
```powershell
python scripts/init_db.py
```

### 4. Create an Admin Account & Optional Sample Data

Create your administrator account interactively or via CLI flags:

```powershell
python scripts/create_admin.py --username admin --email admin@securevote.local --full-name "Chief Election Officer"
```

To populate realistic sample elections (1 active, 1 upcoming, 1 closed with sample tallies), candidates, 5 sample voters (password `Voter@1234`), and a default demo admin (`admin` / `Admin@1234`):

```powershell
python scripts/seed_sample_data.py
```

### 5. Configure SMTP Email Notifications

SecureVote sends **Voting Invitation** and **Vote Confirmation** emails using Python's `smtplib` and `email.message.EmailMessage`.

- **Gmail (TLS on port 587):**
  1. Enable 2-Step Verification on your Google account.
  2. Generate a 16-character **App Password** under Google Account Security.
  3. Set in `.env`:
     ```ini
     MAIL_SERVER=smtp.gmail.com
     MAIL_PORT=587
     MAIL_USE_TLS=true
     MAIL_USE_SSL=false
     MAIL_USERNAME=your-email@gmail.com
     MAIL_PASSWORD=your-16-char-app-password
     MAIL_DEFAULT_SENDER_EMAIL=your-email@gmail.com
     MAIL_SUPPRESS_SEND=false
     ```
- **Mailtrap / Sandbox Testing:** Use your Mailtrap SMTP host (`sandbox.smtp.mailtrap.io`), port `2525` or `587`, username, and password to inspect rendered HTML emails safely without emailing real recipients.
- **Offline Local Demo (No SMTP Server):** Set `MAIL_SUPPRESS_SEND=true` in `.env`. Emails are simulated and recorded in the `notifications` table with status `SUPPRESSED`.

### 6. Run the Application Locally

```powershell
python run.py
```

Open your browser to:
- **Landing Page:** `http://127.0.0.1:5000/`
- **Voter Portal:** `http://127.0.0.1:5000/voter/login`
- **Admin Portal:** `http://127.0.0.1:5000/admin/login`

---

## Running Automated Tests

The test suite covers voter registration, duplicate prevention, authentication, role-based access control, CSRF protection, voting workflows, database-level unique constraints, simultaneous concurrent voting attempts, email content rules, results sealing/publication, and all 13 UI templates.

```powershell
pytest tests -v
```

> Note: The automated `pytest` suite uses an in-memory SQLite compatibility adapter (`DB_BACKEND=sqlite`) and suppressed/mocked SMTP dispatch so all workflows can be verified without requiring live MySQL or external SMTP credentials.
