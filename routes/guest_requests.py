from bson import ObjectId
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from pymongo.errors import PyMongoError

from database.mongodb_connection import get_mongo
from database.mysql_connection import fetch_all
from utils import log_activity, mongo_safe, names_map, notify, now

bp = Blueprint("requests", __name__, url_prefix="/requests")
TYPES = ["Housekeeping", "Food & Beverage", "Maintenance", "Room Change", "Late Check-out", "Other"]


@bp.route("/")
def index():
    st = request.args.get("status", "")

    def load():
        db = get_mongo()
        return (list(db.guest_requests.find({"status": st} if st else {}).sort("created_at", -1)),
                list(db.notifications.find().sort("created_at", -1).limit(30)))
    reqs, notifs = mongo_safe(load, ([], []))
    names = names_map([x["customer_id"] for x in reqs + notifs])
    return render_template("requests.html", reqs=reqs, notifs=notifs, names=names, st=st, types=TYPES,
                           customers=fetch_all("SELECT customer_id, full_name FROM customers ORDER BY full_name"),
                           bookings=fetch_all("SELECT booking_id, customer_id, room_number FROM v_booking_details "
                                              "WHERE status IN ('Confirmed','Checked-in')"))


@bp.route("/add", methods=["POST"])
def add():
    f = request.form
    try:
        cid = int(f["customer_id"])
        get_mongo().guest_requests.insert_one({
            "customer_id": cid, "booking_id": int(f["booking_id"]) if f.get("booking_id") else None,
            "type": f["type"], "priority": f["priority"], "description": f["description"].strip(),
            "status": "Open", "notes": [], "created_at": now()})
        log_activity("request_created", "guest_request", None, customer_id=cid, details={"type": f["type"]})
        notify(cid, "Request received", f"We received your {f['type']} request.", "info")
        flash("Guest request logged.", "success")
    except (ValueError, KeyError):
        flash("Please fill in all required fields.", "danger")
    except PyMongoError as e:
        flash(f"MongoDB error: {e}", "danger")
    return redirect(url_for("requests.index"))


@bp.route("/<rid>/update", methods=["POST"])
def update(rid):
    f, note = request.form, request.form.get("note", "").strip()
    op = {"$set": {"status": f["status"], "updated_at": now()}}
    if note:
        op["$push"] = {"notes": {"by": session.get("admin_username"), "text": note, "at": now()}}
    try:
        db = get_mongo()
        doc = db.guest_requests.find_one_and_update({"_id": ObjectId(rid)}, op)
        if doc:
            notify(doc["customer_id"], "Request update", f"Your {doc['type']} request is now: {f['status']}.", "info")
        flash("Request updated.", "success")
    except Exception as e:
        flash(f"Could not update request: {e}", "danger")
    return redirect(url_for("requests.index"))


@bp.route("/<rid>/delete", methods=["POST"])
def delete(rid):
    try:
        get_mongo().guest_requests.delete_one({"_id": ObjectId(rid)})
        flash("Request deleted.", "success")
    except Exception as e:
        flash(f"Could not delete request: {e}", "danger")
    return redirect(url_for("requests.index"))


@bp.route("/notifications/read", methods=["POST"])
def mark_read():
    try:
        res = get_mongo().notifications.update_many({"read": False}, {"$set": {"read": True}})
        flash(f"{res.modified_count} notification(s) marked as read.", "success")
    except PyMongoError as e:
        flash(f"MongoDB error: {e}", "danger")
    return redirect(url_for("requests.index") + "#notifs")
