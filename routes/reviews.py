from bson import ObjectId
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from pymongo.errors import DuplicateKeyError, PyMongoError

from database.mongodb_connection import get_mongo
from database.mysql_connection import fetch_all, fetch_one
from utils import log_activity, mongo_safe, names_map, now

bp = Blueprint("reviews", __name__, url_prefix="/reviews")


@bp.route("/")
def index():
    def load():
        col = get_mongo().customer_reviews
        return (list(col.find().sort("created_at", -1)),
                list(col.aggregate([{"$group": {"_id": None, "avg": {"$avg": "$rating"}, "n": {"$sum": 1}}}])),
                list(col.aggregate([{"$group": {"_id": "$rating", "n": {"$sum": 1}}}, {"$sort": {"_id": -1}}])),
                col.distinct("booking_id"))
    reviews, agg, dist, reviewed = mongo_safe(load, ([], [], [], []))
    customers = names_map([r["customer_id"] for r in reviews])
    rooms = {r["room_id"]: r["room_number"] for r in fetch_all("SELECT room_id, room_number FROM rooms")}
    eligible = [b for b in fetch_all("""SELECT booking_id, customer_name, room_number FROM v_booking_details
                                        WHERE status='Checked-out' ORDER BY booking_id DESC""")
                if b["booking_id"] not in reviewed]
    summary = {"avg": round(agg[0]["avg"], 2) if agg else 0, "n": agg[0]["n"] if agg else 0}
    return render_template("reviews.html", reviews=reviews, summary=summary, dist={d["_id"]: d["n"] for d in dist},
                           customers=customers, rooms=rooms, eligible=eligible)


@bp.route("/add", methods=["POST"])
def add():
    f = request.form
    try:
        bid, rating = int(f["booking_id"]), int(f["rating"])
        b = fetch_one("SELECT customer_id, room_id, status FROM bookings WHERE booking_id=%s", (bid,))
        if not b or b["status"] != "Checked-out":       # MySQL decides who is allowed to review
            raise ValueError("Only checked-out bookings can be reviewed.")
        get_mongo().customer_reviews.insert_one({
            "booking_id": bid, "customer_id": b["customer_id"], "room_id": b["room_id"], "rating": rating,
            "title": f["title"].strip(), "comment": f["comment"].strip(),
            "aspects": {k: int(f[k]) for k in ("cleanliness", "service", "value")}, "created_at": now()})
        log_activity("review_submitted", "booking", bid, customer_id=b["customer_id"], details={"rating": rating})
        flash("Review saved. Thank you for the feedback!", "success")
    except DuplicateKeyError:
        flash("This booking already has a review.", "warning")
    except (ValueError, KeyError) as e:
        flash(str(e), "danger")
    except PyMongoError as e:
        flash(f"MongoDB error: {e}", "danger")
    return redirect(url_for("reviews.index"))


@bp.route("/<rid>/reply", methods=["POST"])
def reply(rid):
    try:
        get_mongo().customer_reviews.update_one(
            {"_id": ObjectId(rid)},
            {"$set": {"admin_reply": {"text": request.form["reply"].strip(), "by": session.get("admin_username"), "at": now()}}})
        flash("Reply published.", "success")
    except Exception as e:
        flash(f"Could not save reply: {e}", "danger")
    return redirect(url_for("reviews.index"))


@bp.route("/<rid>/delete", methods=["POST"])
def delete(rid):
    try:
        get_mongo().customer_reviews.delete_one({"_id": ObjectId(rid)})
        flash("Review removed.", "success")
    except Exception as e:
        flash(f"Could not delete review: {e}", "danger")
    return redirect(url_for("reviews.index"))
