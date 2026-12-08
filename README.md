# PlateSafe

PlateSafe helps diners with severe food allergies share their allergen requirements with restaurant kitchens through digital Chef Cards and QR codes.

**IT317 · Despues, Charlz David T. · G6**

## Live Deployment
- **Deployment link:** https://platesafe-despues.onrender.com
- **GitHub repository:** https://github.com/RiasWyrtalius/PlateSafe-Despues-Charlz-G6
- **Final SRS/SDD:** [`docs/PlateSafe-Despues-Charlz-G6-SRS.pdf`](docs/PlateSafe-Despues-Charlz-G6-SRS.pdf)

> Hosted on Render's free plan, so the site sleeps when unused. The first load can take up to a minute.

### Test accounts (test passwords only)
| Role | Username | Password |
| --- | --- | --- |
| Diner | `diner_demo` | `PlateSafe#2026` |
| Kitchen Staff | `kitchen_demo` | `PlateSafe#2026` |
| Diner (extra sample data) | `diner_maria` | `PlateSafe#2026` |

`diner_demo` already has three allergens (Peanuts – Anaphylactic, Shellfish – Severe, Milk – Mild), an active Chef Card and a draft Chef Card. `kitchen_demo` can open **All Chef Cards**, the allergen catalog and the rule library.

## Tech Stack
- Django (full stack, Django templates)
- PostgreSQL (Supabase)
- Render (gunicorn + WhiteNoise) for hosting

## User Roles
- **Diner**: manages allergen profile, Chef Cards, QR code, emergency contacts
- **Kitchen Staff**: views Chef Cards, manages the allergen catalog and kitchen rule library, reviews safety checklists

## Phase 1: Account Feature
- Registration with validation (required fields, email format, unique username/email, password confirmation)
- Login/logout with error messages; protected pages via `@login_required`
- Role-based dashboards; users cannot open another role's dashboard
- Profile view and edit (name, email, contact number, photo)

## Phase 2 (Core Feature): Allergen Profile & Chef Card Builder

PlateSafe turns a diner's allergen profile into a Chef Safety Card that kitchen staff can read at a glance.

**Diner**
- Builds an allergen profile: major or custom allergens, each with a severity (Mild, Moderate, Severe, Anaphylactic), plus dietary notes and medical flags.
- Creates Chef Cards from the profile, picks optional kitchen rules and writes a note to the chef.
- Required cross-contamination rules are added automatically for Severe and Anaphylactic allergens and can't be removed.
- Activates one card at a time (activating a new card archives the old one), previews and prints it, edits, archives or deletes cards.
- Changing an active card's allergens, severities or rules creates a new version and returns it to draft.

**Kitchen Staff**
- Views every Chef Card in the system (read-only).
- Manages the major allergen catalog and the preparation rule library.

All data is stored in PostgreSQL (Supabase). Every page requires login, and diners can only see and change their own records.

### Main pages
| URL | Role | What |
| --- | --- | --- |
| `/allergens/` | Diner | Allergen profile (add, edit, remove) |
| `/chef-cards/` | Diner | My Chef Cards |
| `/chef-cards/new/` | Diner | Chef Card builder |
| `/chef-cards/all/` | Kitchen | All Chef Cards |
| `/chef-cards/rules/` | Kitchen | Preparation rule library |
| `/allergens/catalog/` | Kitchen | Allergen catalog |

## Setup
```bash
git clone https://github.com/RiasWyrtalius/PlateSafe-Despues-Charlz-G6.git
cd PlateSafe-Despues-Charlz-G6
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # then fill in your Supabase credentials
python manage.py migrate
python manage.py seed_allergens
python manage.py seed_rules
python manage.py createsuperuser
python manage.py runserver 8080
```

## Testing the core feature
1. Register a **Diner** account and log in.
2. Dashboard → **Add allergen** → add Peanuts as Anaphylactic.
3. **Chef Cards → New Chef Card**: the required rules are already locked in → create → **Activate this card**.
4. Edit the card's rules: it becomes version 2 and goes back to draft.
5. Register a **Kitchen** account: the dashboard links to All Chef Cards and the Rule library.

## Running the Tests (PD3)

```powershell
.\.venv\Scripts\Activate.ps1
python manage.py test                   # all tests
python manage.py test chefcards -v 2    # core feature tests, with names
```

The tests run on a temporary in-memory SQLite database, so they never change the Supabase data. The 23 tests cover valid and invalid input, login required, blocked access to another user's records, role checks, business rules BR-07/13/14/15, the custom 404 page and delete confirmation.

## Deployment Steps (PD4)

Deployed on **Render** (free web service) with the database on **Supabase PostgreSQL**. Work was done on `deploy/production-settings`, merged into `develop`, then `develop` into `main`. Render deploys from `main`.

**1. Production settings (in the code)**
- `SECRET_KEY`, `DEBUG` and the database connection come from environment variables, never from the code.
- `DATABASE_URL` (one connection string) is read with `dj-database-url`. Locally the separate `DB_*` values in `.env` still work.
- `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` come from environment variables, and Render's own hostname (`RENDER_EXTERNAL_HOSTNAME`) is added automatically.
- On Render, HTTPS redirect, secure cookies and HSTS are switched on.
- Static files are collected into `staticfiles/` and served by **WhiteNoise**.
- The app runs on **gunicorn**, not `runserver`.
- With `DEBUG=False`, invalid URLs show the custom `templates/404.html`.

**2. Database (Supabase)**
1. Supabase project → **Connect** → copy the **Session pooler** connection string. Render can't reach the IPv6-only direct connection.
2. Replace `[YOUR-PASSWORD]` with the database password.

**3. Render web service**
1. Render → **New → Web Service** → connect the GitHub repo, branch `main`.
2. Runtime **Python 3**, Build command `bash build.sh`, Start command `gunicorn platesafe.wsgi:application`, Instance type **Free**.
3. Environment variables:

| Key | Value |
| --- | --- |
| `SECRET_KEY` | a long random string |
| `DEBUG` | `False` |
| `DATABASE_URL` | the Supabase session-pooler connection string |
| `ALLOWED_HOSTS` | `platesafe-despues.onrender.com` |
| `CSRF_TRUSTED_ORIGINS` | `https://platesafe-despues.onrender.com` |
| `PYTHON_VERSION` | `3.13.1` |

4. **Create Web Service**. `build.sh` installs the packages, runs `collectstatic`, applies all migrations to Supabase and seeds the allergen catalog, rule library and demo accounts (`seed_demo`).

**4. Checks after deploying**
- Open the link in a private window: it loads over HTTPS with CSS.
- Log in as `diner_demo` and `kitchen_demo` and test the Chef Card flow.
- Open a made-up URL (e.g. `/does-not-exist/`): the custom 404 page appears, not a Django debug page.

**Known limitation:** Render's free plan has no persistent disk, so uploaded profile photos are lost when the service redeploys or restarts. All other data lives in Supabase.

