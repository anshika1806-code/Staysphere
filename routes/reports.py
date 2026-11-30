from flask import Blueprint, render_template

from database.mongodb_connection import get_mongo
from database.mysql_connection import fetch_all, fetch_one
from utils import mongo_safe

bp = Blueprint("reports", __name__, url_prefix="/reports")


@bp.route("/")
def index():
    monthly = fetch_all("SELECT month, revenue, payments FROM v_monthly_revenue ORDER BY month")
    totals = fetch_one("""SELECT COUNT(*) AS total, COALESCE(SUM(status='Cancelled'),0) AS cancelled,
                          COALESCE(SUM(status='Checked-out'),0) AS completed, COALESCE(SUM(status='Checked-in'),0) AS active,
                          COALESCE(SUM(status='Confirmed'),0) AS confirmed FROM bookings""")
    popular = fetch_all("""SELECT rc.name AS category, COUNT(*) AS bookings, SUM(b.room_charges) AS room_revenue
                           FROM bookings b JOIN rooms r ON r.room_id = b.room_id
                           JOIN room_categories rc ON rc.category_id = r.category_id
                           WHERE b.status <> 'Cancelled' GROUP BY rc.category_id, rc.name ORDER BY bookings DESC""")
    occupancy = fetch_all("""SELECT rc.name AS category, COUNT(r.room_id) AS total_rooms,
                             COALESCE(SUM(r.status='Occupied'),0) AS occupied,
                             COALESCE(SUM(r.status='Maintenance'),0) AS maintenance,
                             ROUND(100 * COALESCE(SUM(r.status='Occupied'),0) / NULLIF(COUNT(r.room_id),0), 1) AS pct
                             FROM room_categories rc LEFT JOIN rooms r ON r.category_id = rc.category_id
                             GROUP BY rc.category_id, rc.name""")
    pay_methods = fetch_all("SELECT method, COUNT(*) AS n, SUM(amount) AS total FROM payments GROUP BY method")
    pay_status = fetch_all("SELECT payment_status, COUNT(*) AS n, SUM(total_amount) AS total FROM bills GROUP BY payment_status")
    outstanding = fetch_all("""SELECT * FROM v_bill_summary WHERE balance > 0 AND booking_status <> 'Cancelled'
                               ORDER BY balance DESC""")
    customers = fetch_all("SELECT * FROM v_customer_booking_summary ORDER BY total_billed DESC")
    room_info = {r["room_id"]: r for r in fetch_all(
        "SELECT r.room_id, r.room_number, rc.name AS category FROM rooms r JOIN room_categories rc USING (category_id)")}

    def mongo_part():
        db = get_mongo()
        per_room = list(db.customer_reviews.aggregate([
            {"$group": {"_id": "$room_id", "avg": {"$avg": "$rating"}, "sum": {"$sum": "$rating"}, "n": {"$sum": 1}}},
            {"$sort": {"avg": -1}},
            {"$project": {"room_id": "$_id", "avg": {"$round": ["$avg", 2]}, "sum": 1, "n": 1, "_id": 0}}]))
        dist = list(db.customer_reviews.aggregate([{"$group": {"_id": "$rating", "n": {"$sum": 1}}}, {"$sort": {"_id": 1}}]))
        by_diet = list(db.customer_reviews.aggregate([        # $lookup + $unwind across collections
            {"$lookup": {"from": "guest_preferences", "localField": "customer_id",
                         "foreignField": "customer_id", "as": "pref"}},
            {"$unwind": {"path": "$pref", "preserveNullAndEmptyArrays": True}},
            {"$group": {"_id": "$pref.food.diet", "avg": {"$avg": "$rating"}, "n": {"$sum": 1}}},
            {"$sort": {"avg": -1}},
            {"$project": {"_id": 0, "diet": {"$ifNull": ["$_id", "Not set"]}, "avg": {"$round": ["$avg", 2]}, "n": 1}}]))
        actions = list(db.activity_logs.aggregate([{"$group": {"_id": "$action", "n": {"$sum": 1}}}, {"$sort": {"n": -1}}]))
        top_tags = list(db.guest_preferences.aggregate([{"$unwind": "$tags"}, {"$group": {"_id": "$tags", "n": {"$sum": 1}}},
                                                        {"$sort": {"n": -1}}, {"$limit": 5}]))
        searches = list(db.search_history.aggregate([{"$group": {"_id": "$filters.category", "n": {"$sum": 1}}}, {"$sort": {"n": -1}}]))
        return per_room, dist, by_diet, actions, top_tags, searches
    per_room, dist, by_diet, actions, top_tags, searches = mongo_safe(mongo_part, ([], [], [], [], [], []))

    cat_acc = {}
    for s in per_room:
        info = room_info.get(s["room_id"])
        if info:
            a = cat_acc.setdefault(info["category"], [0, 0])
            a[0] += s["sum"]; a[1] += s["n"]
        s["room_number"] = info["room_number"] if info else "?"
    cat_ratings = {k: round(v[0] / v[1], 2) for k, v in cat_acc.items()}

    return render_template("reports.html", monthly=monthly, totals=totals, popular=popular, occupancy=occupancy,
                           pay_methods=pay_methods, pay_status=pay_status, outstanding=outstanding, customers=customers,
                           per_room=per_room, dist=dist, by_diet=by_diet, actions=actions, top_tags=top_tags,
                           searches=searches, cat_ratings=cat_ratings,
                           charts={"m_labels": [m["month"] for m in monthly], "m_vals": [float(m["revenue"]) for m in monthly],
                                   "pm_labels": [p["method"] for p in pay_methods], "pm_vals": [float(p["total"]) for p in pay_methods],
                                   "cr_labels": list(cat_ratings), "cr_vals": list(cat_ratings.values())})
