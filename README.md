# KeyFit: Know Before You Buy

KeyFit is a Django web app that checks whether a keycap set will fit a mechanical keyboard
**before** you buy it. A user describes a board once as a profile (layout, stem type, form
factor, socket and mounting style). KeyFit then compares it against a curated keycap
database and reports **Compatible**, **Incompatible** or **Partial**, with a key-by-key
**Missing Keys** report.

## Project Development 2: core feature

**Keycap Set Compatibility Checking** (a full vertical slice: PostgreSQL/Supabase -> Django -> templates)

| Part | What it does |
|---|---|
| Keyboard Profiles (CRUD) | Members add, view, edit and delete their own boards (max 10, unique names). |
| Keycap Set Checker | A member picks one of their boards and an approved keycap set; the engine compares stem type, height class and key coverage. |
| Missing Keys report | For a Partial result, lists every key the set is short of, with required vs. available quantity. |
| Check history | Every check is saved with its result and time; members can view or delete their own. The dashboard shows the 10 most recent. |

### How a result is decided
1. Stem type differs from the board's stem -> **Incompatible** (`STEM_MISMATCH`)
2. Keycap height class differs from the board's form factor -> **Incompatible** (`HEIGHT_CLASS_MISMATCH`)
3. Otherwise, if the set has at least the required quantity of every key the layout needs -> **Compatible**
4. Otherwise -> **Partial**, with the short keys listed

Incompatible always takes priority over Partial.

### Roles
- **Member:** full CRUD on their own boards, runs checks, views/deletes their own history. Cannot see other users' data.
- **Admin:** read-only view of all boards and checks on the admin dashboard; manages the catalog (keycap sets, layouts, key definitions) through the Django admin. Admins cannot open member pages (403).

### Standard features (Project Development 1)
Registration, login/logout, role-based dashboards, user profile (all still working).

## Deployment (Project Development 4)

**Deployment link:** https://keyfit-sibi-miguel-g6.onrender.com

Hosted on [Render](https://render.com) (free web service, deployed from `main`) with a Supabase PostgreSQL database.
The first load can be slow because free services sleep when unused.

### Test accounts (test passwords only)

| Role | Username | Password |
|---|---|---|
| Member | Miguel | miguel123123 |
| Admin | miko | miko123123 |

These are created automatically on every deploy by `python manage.py create_test_accounts`.
The sample keycap sets are loaded by `seed_reference` and `seed_keycap_sets`.

### Deployment steps followed
1. Created a Supabase project and copied the **Session pooler** values (host, user `postgres.<ref>`, port 5432, database `postgres`, password).
2. Added `gunicorn` and `whitenoise` to `requirements.txt`; production settings in `keyfit/settings.py`
   (DEBUG from environment, `ALLOWED_HOSTS` / `CSRF_TRUSTED_ORIGINS` including the Render domain, WhiteNoise static files, HTTPS proxy header).
3. On Render: **New > Web Service**, connected this repository, branch `main`, runtime **Python 3**.
4. Build command:
   `pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate --noinput && python manage.py seed_reference && python manage.py seed_keycap_sets && python manage.py create_test_accounts`
5. Start command: `gunicorn keyfit.wsgi:application`
6. Environment variables on Render (never committed): `SECRET_KEY`, `DEBUG=False`, `SECURE_SSL_REDIRECT=True`,
   `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`. Render supplies `RENDER_EXTERNAL_HOSTNAME`, which is added to `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` automatically.
7. Opened the deployed link in a private window and tested login, the core feature and the custom 404 page.

## Running the tests

```bash
python manage.py test
```

The tests run on a temporary in-memory SQLite database (switched on automatically by
`manage.py test`), so they need no database values in `.env` and never touch the Supabase data.
Run one app or class with `python manage.py test compat` or
`python manage.py test compat.tests.LoginRequiredTests`.

| Area | What is covered |
|---|---|
| Valid input | Saving a board; Compatible, Partial (with Missing Keys) and Incompatible check results |
| Invalid input | Short or blank board name, duplicate name (case-insensitive), 10-board limit, bad choices, empty check form, unapproved keycap set |
| Login required | Every feature URL redirects anonymous users to login; anonymous POSTs change nothing |
| Blocked access | Another member's board or check returns 404 on view, edit and delete; cannot check against another member's board |
| Roles, methods, errors | Admin gets 403 on member pages and members on the admin dashboard; delete needs POST; CSRF enforced; custom 404 for bad IDs and URLs |
| Data integrity | Cascade on board delete, case-insensitive uniqueness enforced by the database, in-use keycap sets protected |
| Standard features | Registration, login/logout, role-based dashboard, user profile |

## Hardening (Project Development 3)
- Server-side validation on every form, with success and error messages for each action.
- Custom 403, 404 and 500 pages; `DEBUG` is controlled from `.env`.
- Login and role checks live in the views (`@login_required` + `@role_required`); every record is
  looked up through the owner's queryset, so changing an ID in the URL returns 404.
- Create, update and delete use POST with CSRF tokens; deletes show a confirmation page first;
  every successful POST redirects.
- Case-insensitive unique board names enforced by the database; the 10-board limit is checked under a
  row lock so a double submit cannot exceed it; multi-step saves run in `transaction.atomic()`.

## Tech stack
Django (templates) and PostgreSQL via Supabase.

## Setup
```bash
git clone https://github.com/MiguelCarlosSibi/KeyFit-Sibi-Miguel-G6.git
cd KeyFit-Sibi-Miguel-G6
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and fill in your Supabase database values and a secret key
(use the **Session pooler** connection details). `.env` is git-ignored and must never be committed.

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Django secret key (required; the app refuses to start without it) |
| `DEBUG` | `True` for local development only. Defaults to `False`, so the custom 404/403/500 pages are shown instead of Django's debug pages |
| `ALLOWED_HOSTS` | Comma-separated hosts, default `localhost,127.0.0.1` |
| `SECURE_COOKIES` | Secure session/CSRF cookies when `DEBUG=False`. Set to `False` only to test over plain `http://localhost` |
| `DB_*` | Supabase PostgreSQL connection values |

For local development set `DEBUG=True`. Then:

```bash
python manage.py migrate
python manage.py seed_reference        # stem types, key definitions, layouts
python manage.py seed_keycap_sets      # sample keycap sets so the checker can be tried
python manage.py createsuperuser
python manage.py runserver 8080
```

New accounts are members. To make an admin, set the user's role:

```bash
python manage.py shell -c "from accounts.models import User; u=User.objects.get(username='YOUR_USERNAME'); u.role='admin'; u.is_staff=True; u.is_superuser=True; u.save()"
```

The seeded keycap sets are **sample data**. Add real, verified sets in the Django admin
(`/admin/`) under *Keycap sets*.

## Branching
`main` (stable) <- `develop` (integration) <- `feature/*` (one branch per feature),
merged through pull requests.
