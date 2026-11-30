# StaySphere - Smart Hotel Booking & Reservation Management System
Flask + MySQL (relational, source of truth) + MongoDB (flexible guest data).

## Run locally
1. Install Python 3.10+, MySQL 8.x, MongoDB Community 6+ (both services running).
2. `python -m venv venv` then activate it (`venv\Scripts\activate` on Windows, `source venv/bin/activate` on Mac/Linux).
3. `pip install -r requirements.txt`
4. Set your MySQL password in `config.py` (or env var `MYSQL_PASSWORD`).
5. Load MySQL scripts IN THIS ORDER (Workbench: File > Open SQL Script > run; or CLI):
   ```
   mysql -u root -p < database/mysql_schema.sql
   mysql -u root -p < database/mysql_sample_data.sql
   mysql -u root -p < database/mysql_procedures.sql
   mysql -u root -p < database/mysql_triggers.sql
   mysql -u root -p < database/mysql_views.sql
   ```
6. Seed MongoDB: `python database/mongodb_seed.py`
7. `python app.py` -> open http://127.0.0.1:5000 -> login `admin` / `admin123`

## Synchronisation (MySQL <-> MongoDB)
* Common key: MySQL `customers.customer_id` is stored as `customer_id` in every Mongo customer document
  (plus `booking_id`, `room_id` references on reviews/requests).
* MySQL commits FIRST. Mongo writes follow. There is NO cross-database atomic transaction.
* If a Mongo write fails: retried 3 times, then parked in MySQL table `sync_outbox`. The dashboard shows
  a "retry" button that replays pending items (`utils.retry_outbox`). Operations are idempotent (upserts / delete_many).
* Customer delete: MySQL delete first (blocked by FK if bookings exist), Mongo purge afterwards (queued if it fails).
* Reviews: MySQL validates the booking is Checked-out; Mongo stores the review (unique index on booking_id).
