from datetime import date

import pymysql
from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for

from database.mysql_connection import execute, fetch_all, transaction
from utils import db_msg, log_activity, mongo_write, notify

bp = Blueprint("bookings", __name__, url_prefix="/bookings")


class BookingError(Exception):
    pass


@bp.route("/")
def index():
    status, q = request.args.get("status", ""), request.args.get("q", "").strip()
    sql, args = "SELECT * FROM v_booking_details WHERE 1=1", []
    if status:
        sql += " AND status=%s"; args.append(status)
    if q:
        sql += " AND (customer_name LIKE %s OR room_number LIKE %s)"; args += [f"%{q}%"] * 2
    bookings = fetch_all(sql + " ORDER BY booking_id DESC", args)
    return render_template("bookings.html", bookings=bookings, status=status, q=q,
                           customers=fetch_all("SELECT customer_id, full_name FROM customers ORDER BY full_name"),
                           categories=fetch_all("SELECT name FROM room_categories"), today=date.today().isoformat())


@bp.route("/available")
def available():
    ci, co, cat = request.args.get("check_in"), request.args.get("check_out"), request.args.get("category", "")
    cap = request.args.get("capacity", type=int) or 1
    if not ci or not co or co <= ci:
        return jsonify([])
    rows = fetch_all("""
        SELECT r.room_id, r.room_number, rc.name AS category, r.price_per_night, r.capacity
        FROM rooms r JOIN room_categories rc ON rc.category_id = r.category_id
        WHERE r.status <> 'Maintenance' AND r.capacity >= %s AND (%s = '' OR rc.name = %s)
          AND r.room_id NOT IN (SELECT room_id FROM bookings
                                WHERE status IN ('Confirmed','Checked-in')
                                  AND check_in_date < %s AND check_out_date > %s)
        ORDER BY r.price_per_night""", (cap, cat, cat, co, ci))
    for r in rows:
        r["price_per_night"] = float(r["price_per_night"])
    if request.args.get("log"):   # explicit "Find rooms" click -> store in MongoDB search_history
        mongo_write("search", customer_id=request.args.get("customer_id", type=int),
                    filters={"category": cat or None, "min_capacity": cap, "check_in": ci, "check_out": co},
                    results_count=len(rows))
    return jsonify(rows)


@bp.route("/create", methods=["POST"])
def create():    
    f = request.form
    try:
        rid, guests = int(f["room_id"]), int(f.get("guests") or 1)
        ci, co = date.fromisoformat(f["check_in"]), date.fromisoformat(f["check_out"])
    except (KeyError, ValueError):
        flash("Please choose a customer, dates and an available room.", "danger")
        return redirect(url_for("bookings.index"))
    if co <= ci:
        flash("Check-out must be after check-in.", "danger")
        return redirect(url_for("bookings.index"))
    if ci < date.today():
        flash("Check-in date cannot be in the past.", "danger")
        return redirect(url_for("bookings.index"))

    if f.get("customer_id") == "new":          # register the guest first
        try:
            cid = execute("""INSERT INTO customers(full_name,email,phone,address,id_proof_type,id_proof_number)
                             VALUES(%s,%s,%s,%s,%s,%s)""",
                          (f["new_name"].strip(), f["new_email"].strip().lower(), f["new_phone"].strip(),
                           f.get("new_address", "").strip(), f["new_id_type"], f["new_id_number"].strip()))
        except pymysql.IntegrityError:
            flash("A customer with this email or ID proof already exists - select them from the list.", "danger")
            return redirect(url_for("bookings.index"))
        except (KeyError, pymysql.MySQLError) as e:
            flash(f"Could not register customer: {e}", "danger")
            return redirect(url_for("bookings.index"))
        mongo_write("init_prefs", customer_id=cid)
        log_activity("customer_registered", "customer", cid, customer_id=cid)
    else:
        try:
            cid = int(f["customer_id"])
        except (KeyError, ValueError):
            flash("Please select a customer.", "danger")
            return redirect(url_for("bookings.index"))
    try:
        with transaction() as cur:                      # START TRANSACTION ... COMMIT / ROLLBACK
            cur.execute("SELECT price_per_night, capacity, status FROM rooms WHERE room_id=%s FOR UPDATE", (rid,))
            room = cur.fetchone()                       # row lock serialises concurrent bookings of this room
            if not room:
                raise BookingError("Room not found.")
            if room["status"] == "Maintenance":
                raise BookingError("Room is under maintenance.")
            if guests > room["capacity"]:
                raise BookingError(f"This room holds at most {room['capacity']} guest(s).")
            cur.execute("""SELECT booking_id FROM bookings WHERE room_id=%s AND status IN ('Confirmed','Checked-in')
                           AND check_in_date < %s AND check_out_date > %s FOR UPDATE""", (rid, co, ci))
            if cur.fetchone():
                raise BookingError("Room is already booked for the selected dates.")
            cur.execute("""INSERT INTO bookings(customer_id,room_id,check_in_date,check_out_date,guests,room_charges)
                           VALUES(%s,%s,%s,%s,%s,%s)""",
                        (cid, rid, ci, co, guests, room["price_per_night"] * (co - ci).days))
            bid = cur.lastrowid
            cur.execute("CALL sp_generate_bill(%s)", (bid,))
    except BookingError as e:
        flash(str(e), "danger")
    except pymysql.MySQLError as e:
        flash(f"Booking failed (rolled back): {db_msg(e)}", "danger")
    else:
        flash(f"Booking #{bid} confirmed and bill generated.", "success")
        log_activity("booking_created", "booking", bid, customer_id=cid, details={"room_id": rid})
        notify(cid, "Booking confirmed", f"Your booking #{bid} from {ci} to {co} is confirmed.", "success")
    return redirect(url_for("bookings.index"))


def _transition(bid, expected, new_status, set_clause, error, after_sql=None):
    """Lock the booking row, verify its current status, apply the change atomically."""
    with transaction() as cur:
        cur.execute("SELECT customer_id, room_id, status FROM bookings WHERE booking_id=%s FOR UPDATE", (bid,))
        b = cur.fetchone()
        if not b or b["status"] != expected:
            raise BookingError(error)
        if new_status == "Checked-in":
            cur.execute("SELECT 1 FROM bookings WHERE room_id=%s AND status='Checked-in'", (b["room_id"],))
            if cur.fetchone():
                raise BookingError("The room is still occupied by another guest.")
        cur.execute(f"UPDATE bookings SET status=%s{set_clause} WHERE booking_id=%s", (new_status, bid))
        if after_sql:
            cur.execute(after_sql, (bid,))
    return b["customer_id"]


@bp.route("/<int:bid>/checkin", methods=["POST"])
def check_in(bid):
    try:
        cid = _transition(bid, "Confirmed", "Checked-in", ", actual_check_in=NOW()", "Only confirmed bookings can be checked in.")
    except BookingError as e:
        flash(str(e), "danger"); return redirect(url_for("bookings.index"))
    except pymysql.MySQLError as e:
        flash(db_msg(e), "danger"); return redirect(url_for("bookings.index"))
    flash(f"Booking #{bid} checked in. Room marked Occupied.", "success")
    log_activity("check_in", "booking", bid, customer_id=cid)
    notify(cid, "Checked in", "Welcome! Enjoy your stay.", "success")
    return redirect(url_for("bookings.index"))


@bp.route("/<int:bid>/checkout", methods=["POST"])
def check_out(bid):
    try:
        cid = _transition(bid, "Checked-in", "Checked-out", ", actual_check_out=NOW()",
                          "Only checked-in bookings can be checked out.", "CALL sp_generate_bill(%s)")
    except BookingError as e:
        flash(str(e), "danger"); return redirect(url_for("bookings.index"))
    except pymysql.MySQLError as e:
        flash(db_msg(e), "danger"); return redirect(url_for("bookings.index"))
    flash(f"Booking #{bid} checked out. Room is available again - final bill generated.", "success")
    log_activity("check_out", "booking", bid, customer_id=cid)
    notify(cid, "Thank you for staying", "We would love your feedback on your stay.", "info")
    return redirect(url_for("payments.index"))


@bp.route("/<int:bid>/cancel", methods=["POST"])
def cancel(bid):
    try:
        cid = _transition(bid, "Confirmed", "Cancelled", "", "Only confirmed bookings can be cancelled.")
    except BookingError as e:
        flash(str(e), "danger"); return redirect(url_for("bookings.index"))
    except pymysql.MySQLError as e:
        flash(db_msg(e), "danger"); return redirect(url_for("bookings.index"))
    flash(f"Booking #{bid} cancelled.", "success")
    log_activity("booking_cancelled", "booking", bid, customer_id=cid)
    notify(cid, "Booking cancelled", f"Your booking #{bid} has been cancelled.", "warning")
    return redirect(url_for("bookings.index"))
