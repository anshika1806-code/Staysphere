"""Creates MongoDB collections with $jsonSchema validation, indexes and sample documents.
Run AFTER the MySQL scripts (documents reference MySQL customer_id / booking_id / room_id).
Usage:  python database/mongodb_seed.py        (run from the StaySphere folder)
"""
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pymongo import ASCENDING, DESCENDING  # noqa: E402

from database.mongodb_connection import get_mongo  # noqa: E402

INT = ["int", "long"]


def schema(required, props):
    return {"$jsonSchema": {"bsonType": "object", "required": required, "properties": props}}


VALIDATORS = {
    "customer_reviews": schema(
        ["booking_id", "customer_id", "room_id", "rating", "created_at"],
        {"booking_id": {"bsonType": INT}, "customer_id": {"bsonType": INT}, "room_id": {"bsonType": INT},
         "rating": {"bsonType": INT, "minimum": 1, "maximum": 5},
         "title": {"bsonType": "string"}, "comment": {"bsonType": "string", "maxLength": 2000},
         "aspects": {"bsonType": "object"}, "created_at": {"bsonType": "date"}}),
    "guest_preferences": schema(
        ["customer_id", "updated_at"],
        {"customer_id": {"bsonType": INT}, "food": {"bsonType": "object"}, "room": {"bsonType": "object"},
         "tags": {"bsonType": "array", "items": {"bsonType": "string"}}, "updated_at": {"bsonType": "date"}}),
    "activity_logs": schema(
        ["action", "ts"],
        {"action": {"bsonType": "string"}, "ts": {"bsonType": "date"}, "actor": {"bsonType": "object"},
         "entity": {"bsonType": "object"}, "customer_id": {"bsonType": ["int", "long", "null"]}}),
    "notifications": schema(
        ["customer_id", "title", "message", "read", "created_at"],
        {"customer_id": {"bsonType": INT}, "title": {"bsonType": "string"}, "message": {"bsonType": "string"},
         "read": {"bsonType": "bool"}, "created_at": {"bsonType": "date"}}),
    "guest_requests": schema(
        ["customer_id", "type", "description", "priority", "status", "created_at"],
        {"customer_id": {"bsonType": INT}, "booking_id": {"bsonType": ["int", "long", "null"]},
         "type": {"enum": ["Housekeeping", "Food & Beverage", "Maintenance", "Room Change", "Late Check-out", "Other"]},
         "priority": {"enum": ["Low", "Medium", "High"]},
         "status": {"enum": ["Open", "In Progress", "Resolved"]},
         "notes": {"bsonType": "array"}, "created_at": {"bsonType": "date"}}),
    "search_history": schema(
        ["filters", "searched_at"],
        {"customer_id": {"bsonType": ["int", "long", "null"]}, "filters": {"bsonType": "object"},
         "results_count": {"bsonType": INT}, "searched_at": {"bsonType": "date"}}),
}

INDEXES = {
    "customer_reviews": [([("booking_id", ASCENDING)], {"unique": True}),
                         ([("room_id", ASCENDING), ("rating", DESCENDING)], {}),          # compound
                         ([("customer_id", ASCENDING), ("created_at", DESCENDING)], {})],  # compound
    "guest_preferences": [([("customer_id", ASCENDING)], {"unique": True})],
    "activity_logs": [([("customer_id", ASCENDING), ("ts", DESCENDING)], {}),
                      ([("action", ASCENDING), ("ts", DESCENDING)], {}),
                      ([("ts", ASCENDING)], {"expireAfterSeconds": 60 * 60 * 24 * 365})],  # TTL: 1 year
    "notifications": [([("customer_id", ASCENDING), ("read", ASCENDING), ("created_at", DESCENDING)], {})],
    "guest_requests": [([("status", ASCENDING), ("priority", ASCENDING)], {}), ([("customer_id", ASCENDING)], {})],
    "search_history": [([("customer_id", ASCENDING), ("searched_at", DESCENDING)], {})],
}


def ago(days):
    return datetime.now(timezone.utc) - timedelta(days=days)


def main():
    db = get_mongo()
    for name, validator in VALIDATORS.items():
        db.drop_collection(name)
        db.create_collection(name, validator=validator, validationLevel="strict", validationAction="error")
        for keys, opts in INDEXES.get(name, []):
            db[name].create_index(keys, **opts)

    prefs = [
        (1, "Vegetarian", ["Peanuts"], ["North Indian", "Italian"], "King", "High", "City", False, "Needs quiet room", ["VIP", "Returning"]),
        (2, "Non-Vegetarian", [], ["Continental"], "Queen", "Low", "Garden", False, "Late arrival expected", ["Business"]),
        (3, "Vegan", ["Dairy"], ["Mediterranean"], "King", "Middle", "Pool", False, "", ["Anniversary"]),
        (4, "Jain", [], ["South Indian"], "Twin", "Low", "Garden", False, "Early breakfast", []),
        (5, "Non-Vegetarian", ["Shellfish"], ["Rajasthani"], "Queen", "High", "City", True, "", ["Business"]),
        (6, "Vegetarian", [], ["Chinese"], "Queen", "Middle", "Courtyard", False, "Extra pillows", []),
        (7, "No preference", [], [], "Twin", "Low", "Any", False, "", []),
        (8, "Eggetarian", [], ["Hyderabadi"], "King", "High", "City", False, "Birthday stay", ["Celebration"]),
    ]
    db.guest_preferences.insert_many([{
        "customer_id": c, "food": {"diet": d, "allergies": al, "cuisines": cu},      # embedded documents
        "room": {"bed_type": bed, "floor": fl, "view": vw, "smoking": sm},
        "additional": add, "tags": tg, "updated_at": ago(5)} for c, d, al, cu, bed, fl, vw, sm, add, tg in prefs])

    # booking_id, customer_id, room_id, rating, title, comment, (cleanliness, service, value), days ago
    reviews = [
        (1, 1, 4, 5, "Perfect stay", "Spotless room and very warm staff.", (5, 5, 4), 95),
        (2, 2, 7, 4, "Great city view", "Loved the view; breakfast was a bit slow.", (5, 3, 4), 75),
        (3, 3, 10, 5, "Luxury done right", "The suite exceeded expectations.", (5, 5, 5), 55),
        (4, 4, 1, 3, "Decent for the price", "Comfortable but a little noisy near the lobby.", (4, 3, 3), 40),
        (5, 5, 5, 4, "Good value", "Courtyard view was lovely.", (4, 4, 5), 25),
        (6, 6, 8, 5, "Wonderful lounge", "Lounge access made the trip special.", (5, 5, 4), 15),
    ]
    db.customer_reviews.insert_many([{
        "booking_id": b, "customer_id": c, "room_id": r, "rating": rt, "title": t, "comment": cm,
        "aspects": {"cleanliness": a[0], "service": a[1], "value": a[2]}, "created_at": ago(d)}
        for b, c, r, rt, t, cm, a, d in reviews])

    db.guest_requests.insert_many([
        {"customer_id": 1, "booking_id": 8, "type": "Housekeeping", "priority": "Medium",
         "description": "Please add two extra towels and a baby cot.", "status": "Open", "notes": [], "created_at": ago(1)},
        {"customer_id": 1, "booking_id": 8, "type": "Food & Beverage", "priority": "Low",
         "description": "Jain breakfast at 7 AM tomorrow.", "status": "In Progress",
         "notes": [{"by": "admin", "text": "Informed kitchen", "at": ago(1)}], "created_at": ago(1)},
        {"customer_id": 2, "booking_id": 9, "type": "Late Check-out", "priority": "High",
         "description": "Flight is at 9 PM; requesting 6 PM check-out.", "status": "Open", "notes": [], "created_at": ago(0)},
    ])
    db.notifications.insert_many([
        {"customer_id": 1, "title": "Checked in", "message": "Welcome to StaySphere! Your room is 402.",
         "type": "success", "read": False, "created_at": ago(2)},
        {"customer_id": 2, "title": "Booking confirmed", "message": "Room 203 is reserved for you.",
         "type": "info", "read": False, "created_at": ago(3)},
    ])
    db.search_history.insert_many([
        {"customer_id": 8, "filters": {"category": "Deluxe", "min_capacity": 2,
                                       "check_in": "2026-12-10", "check_out": "2026-12-13"},
         "results_count": 3, "searched_at": ago(6)},
        {"customer_id": None, "filters": {"category": "Suite", "min_capacity": 4}, "results_count": 2, "searched_at": ago(2)},
    ])
    db.activity_logs.insert_many([
        {"actor": {"type": "admin", "username": "admin"}, "action": "booking_created",
         "entity": {"type": "booking", "id": 9}, "customer_id": 2, "details": {"room": "203"}, "ts": ago(3)},
        {"actor": {"type": "admin", "username": "admin"}, "action": "check_in",
         "entity": {"type": "booking", "id": 8}, "customer_id": 1, "details": {}, "ts": ago(2)},
        {"actor": {"type": "admin", "username": "admin"}, "action": "payment_received",
         "entity": {"type": "bill", "id": 7}, "customer_id": 1, "details": {"amount": 20000}, "ts": ago(2)},
    ])
    print("MongoDB seeded:", {n: db[n].count_documents({}) for n in VALIDATORS})


if __name__ == "__main__":
    main()
