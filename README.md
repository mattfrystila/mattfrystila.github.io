# Éter Ops

A lean bookkeeping and CRM web app for Éter, covering event tracking, payments, expenses, and guest relationships in a single responsive dashboard.

## Features

- **Dashboard** with real-time revenue, expense, and net result widgets, upcoming event projections, and top customers.
- **Events management** including per-event P&L, bookings, payments, and expenses with quick-add forms.
- **Bookings workflow** with rapid entry, automatic customer creation, and one-click payment capture.
- **Customer CRM** highlighting lifetime value, tastes, attendance history, and segmentation filters.
- **Expenses & investments** tracker with category, event attribution, and capex insights.

All metrics recalculate instantly as new payments or expenses are recorded.

## Tech stack

- [Flask](https://flask.palletsprojects.com/) + [SQLAlchemy](https://www.sqlalchemy.org/) backend
- SQLite database (default `eter.db` in the project root)
- Server-rendered HTML with a dark, responsive UI

## Getting started

1. Create and activate a virtual environment (optional but recommended).
2. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Run the development server:

   ```bash
   flask --app app run --debug
   ```

   The app seeds demo data on first launch.

4. Sign in with the default credentials:
   - **Username:** `admin`
   - **Password:** `eter1234`

   Override these via the `APP_USERNAME` and `APP_PASSWORD` environment variables for production.

## Configuration

Environment variables:

| Variable | Description | Default |
| --- | --- | --- |
| `DATABASE_URL` | SQLAlchemy database URI | `sqlite:///eter.db` |
| `APP_SECRET_KEY` | Flask session secret | `super-secret-key` |
| `APP_USERNAME` | Admin username | `admin` |
| `APP_PASSWORD` | Admin password | `eter1234` |

## Database schema

The app models the following entities:

- **customers** — contact info, source, tastes, notes
- **events** — metadata, pricing, capacity, status, theme tags
- **bookings** — customer ↔ event reservations with seat counts and status
- **payments** — cash or bank transfer income, linked to bookings/events/customers
- **expenses** — operational outflows, event attribution, and capex tracking

Investments are managed via expenses with `is_capex = true` and optional `useful_life_months`.

## Production notes

- Use a persistent database (e.g., PostgreSQL) by setting `DATABASE_URL` accordingly.
- Configure a strong `APP_SECRET_KEY` and secure admin credentials.
- Serve behind a production-ready WSGI server such as gunicorn or uwsgi.
- Regularly export the SQLite database for backups if using the default setup.

## License

MIT
