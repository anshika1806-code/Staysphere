import pymysql
from flask import Blueprint, flash, redirect, render_template, request, url_for
from pymongo.errors import PyMongoError

from database.mongodb_connection import get_mongo
from database.mysql_connection import execute, fetch_all, fetch_one
from utils import db_msg, log_activity, mongo_safe, mongo_write, notify, now

bp = Blueprint("customers", __name__, url_prefix="/customers")
ID_TYPES = ["Aadhaar", "Passport", "Driving License", "Voter ID", "PAN"]


@bp.route("/")
def index():
    q = request.args.get("q", "").strip()
    sql = "SELECT * FROM v_customer_booking_summary"
    args = None
    if q:
        sql += " WHERE full_name LIKE %s OR email LIKE %s"
        args = (f"%{q}%", f"%{q}%")
    rows = fetch_all(sql + " ORDER BY customer_id DESC", args)
    full = {c["customer_id"]: c for c in fetch_all("SELECT * FROM customers")}
    for r in rows:
        r.update({k: full[r["customer_id"]][k] for k in ("phone", "address", "id_proof_type", "id_proof_number")})
    return render_template("customers.html", customers=rows, q=q, id_types=ID_TYPES)


def _values(f):
    return (f["full_name"].strip(), f["email"].strip().lower(), f["phone"].strip(), f["address"].strip(),
            f["id_proof_type"], f["id_proof_number"].strip())


@bp.route("/add", methods=["POST"])
def add():
    try:   # 1) MySQL is the source of truth -> commit first
        cid = execute("""INSERT INTO customers(full_name,email,phone,address,id_proof_type,id_proof_number)
                         VALUES(%s,%s,%s,%s,%s,%s)""", _values(request.form))
    except pymysql.IntegrityError:
        flash("A customer with this email or ID proof already exists.", "danger")
        return redirect(url_for("customers.index"))
    except pymysql.MySQLError as e:
        flash(f"Could not register customer: {db_msg(e)}", "danger")
        return redirect(url_for("customers.index"))
    # 2) MongoDB follow-up (retry, then outbox if still failing)
    ok = mongo_write("init_prefs", customer_id=cid)
    log_activity("customer_registered", "customer", cid, customer_id=cid)
    notify(cid, "Welcome to StaySphere", "Your guest profile has been created.", "success")
    flash("Customer registered." if ok else "Customer registered; MongoDB sync queued for retry.",
          "success" if ok else "warning")
    return redirect(url_for("customers.index"))


@bp.route("/update/<int:cid>", methods=["POST"])
def update(cid):
    try:
        execute("""UPDATE customers SET full_name=%s,email=%s,phone=%s,address=%s,id_proof_type=%s,
                   id_proof_number=%s WHERE customer_id=%s""", _values(request.form) + (cid,))
        log_activity("customer_updated", "customer", cid, customer_id=cid)
        flash("Customer updated.", "success")
    except pymysql.MySQLError as e:
        flash(f"Could not update customer: {db_msg(e)}", "danger")
    return redirect(request.referrer or url_for("customers.index"))


@bp.route("/delete/<int:cid>", methods=["POST"])
def delete(cid):
    try:
        execute("DELETE FROM customers WHERE customer_id=%s", (cid,))
    except pymysql.IntegrityError:
        flash("Customer has booking history and cannot be deleted (financial records must be kept).", "warning")
        return redirect(url_for("customers.index"))
    except pymysql.MySQLError as e:
        flash(db_msg(e), "danger")
        return redirect(url_for("customers.index"))
    mongo_write("purge_customer", customer_id=cid)    # compensation: queued if Mongo is down
    log_activity("customer_deleted", "customer", cid)
    flash("Customer deleted.", "success")
    return redirect(url_for("customers.index"))


@bp.route("/<int:cid>")
def detail(cid):
    c = fetch_one("SELECT * FROM customers WHERE customer_id=%s", (cid,))
    if not c:
        flash("Customer not found.", "danger")
        return redirect(url_for("customers.index"))
    bookings = fetch_all("SELECT * FROM v_booking_details WHERE customer_id=%s ORDER BY check_in_date DESC", (cid,))

    def load():
        db = get_mongo()
        return (db.guest_preferences.find_one({"customer_id": cid}) or {},
                list(db.guest_requests.find({"customer_id": cid}).sort("created_at", -1).limit(10)),
                list(db.customer_reviews.find({"customer_id": cid}).sort("created_at", -1)),
                list(db.activity_logs.find({"customer_id": cid}).sort("ts", -1).limit(8)))
    prefs, reqs, revs, acts = mongo_safe(load, ({}, [], [], []))
    return render_template("customer_detail.html", c=c, bookings=bookings, prefs=prefs, reqs=reqs,
                           revs=revs, acts=acts, id_types=ID_TYPES)


def _split(s):
    return [x.strip() for x in s.split(",") if x.strip()]


@bp.route("/<int:cid>/preferences", methods=["POST"])
def preferences(cid):
    f = request.form
    try:
        get_mongo().guest_preferences.update_one(
            {"customer_id": cid},
            {"$set": {"food.diet": f["diet"], "food.allergies": _split(f["allergies"]),
                      "food.cuisines": _split(f["cuisines"]), "room.bed_type": f["bed_type"],
                      "room.floor": f["floor"], "room.view": f["view"], "room.smoking": "smoking" in f,
                      "additional": f["additional"].strip(), "updated_at": now()},
             "$setOnInsert": {"tags": []}}, upsert=True)
        log_activity("preferences_updated", "customer", cid, customer_id=cid)
        flash("Guest preferences saved.", "success")
    except PyMongoError as e:
        flash(f"MongoDB error: {e}", "danger")
    return redirect(url_for("customers.detail", cid=cid))


@bp.route("/<int:cid>/tag", methods=["POST"])
def tag(cid):
    t, action = request.form["tag"].strip(), request.form["action"]
    try:
        op = {"$addToSet": {"tags": t}} if action == "add" else {"$pull": {"tags": t}}
        if action == "add":
            op["$set"] = {"updated_at": now()}
        get_mongo().guest_preferences.update_one({"customer_id": cid}, op, upsert=(action == "add"))
    except PyMongoError as e:
        flash(f"MongoDB error: {e}", "danger")
    return redirect(url_for("customers.detail", cid=cid))
