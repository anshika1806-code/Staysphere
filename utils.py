"""Cross-database helpers: MongoDB writes with retry + MySQL outbox (compensation)."""
import json
import time
from datetime import datetime, timezone

from flask import flash, session
from pymongo.errors import PyMongoError

from database.mongodb_connection import get_mongo
from database.mysql_connection import execute, fetch_all

PURGE_COLLECTIONS = ("guest_preferences", "customer_reviews", "guest_requests",
                     "notifications", "search_history")   # activity_logs kept as audit trail


def now():
    return datetime.now(timezone.utc)


def db_msg(e):
    return e.args[1] if len(e.args) > 1 else str(e)


def _apply(kind, d):
    """Idempotent-where-it-matters Mongo operations, also used to replay the outbox."""
    db = get_mongo()
    ts = datetime.fromisoformat(d.pop("ts")) if "ts" in d else now()
    if kind == "activity_log":
        db.activity_logs.insert_one({**d, "ts": ts})
    elif kind == "notification":
        db.notifications.insert_one({**d, "read": False, "created_at": ts})
    elif kind == "search":
        db.search_history.insert_one({**d, "searched_at": ts})
    elif kind == "init_prefs":   # upsert => safe to retry
        db.guest_preferences.update_one(
            {"customer_id": d["customer_id"]},
            {"$setOnInsert": {
                              "food": {"diet": "No preference", "allergies": [], "cuisines": []},
                              "room": {}, "tags": [], "additional": "", "updated_at": ts}},
            upsert=True)
    elif kind == "purge_customer":   # delete_many => safe to retry
        for c in PURGE_COLLECTIONS:
            db[c].delete_many({"customer_id": d["customer_id"]})
    else:
        raise ValueError(f"unknown outbox kind {kind}")


def mongo_write(kind, **data):
    """MySQL has already committed. Try Mongo 3x; if it still fails, park the operation in
    MySQL's sync_outbox so it can be replayed later (eventual consistency, NOT atomicity)."""
    data["ts"] = now().isoformat()
    for attempt in range(3):
        try:
            _apply(kind, dict(data))
            return True
        except Exception:
            time.sleep(0.2 * (attempt + 1))
    try:
        execute("INSERT INTO sync_outbox(kind, payload) VALUES(%s, %s)",
                (kind, json.dumps(data, default=str)))
    except Exception:
        pass
    return False


def retry_outbox():
    done = 0
    for row in fetch_all("SELECT * FROM sync_outbox WHERE status='Pending' ORDER BY outbox_id LIMIT 200"):
        try:
            _apply(row["kind"], json.loads(row["payload"]))
            execute("UPDATE sync_outbox SET status='Done', processed_at=NOW() WHERE outbox_id=%s",
                    (row["outbox_id"],))
            done += 1
        except Exception:
            execute("UPDATE sync_outbox SET attempts=attempts+1 WHERE outbox_id=%s", (row["outbox_id"],))
    return done


def log_activity(action, entity_type, entity_id, customer_id=None, details=None):
    details = json.loads(json.dumps(details or {}, default=str))
    mongo_write("activity_log", actor={"type": "admin", "username": session.get("admin_username")},
                action=action, entity={"type": entity_type, "id": entity_id},
                customer_id=customer_id, details=details)


def notify(customer_id, title, message, ntype="info"):
    mongo_write("notification", customer_id=customer_id, title=title, message=message, type=ntype)


def mongo_safe(fn, default=None):
    try:
        return fn()
    except PyMongoError:
        flash("MongoDB is unreachable - some data is not shown.", "warning")
        return default


def names_map(ids):
    ids = tuple(set(ids))
    if not ids:
        return {}
    rows = fetch_all("SELECT customer_id, full_name FROM customers WHERE customer_id IN %s", (ids,))
    return {r["customer_id"]: r["full_name"] for r in rows}
