from decimal import Decimal, InvalidOperation

import pymysql
from flask import Blueprint, flash, redirect, render_template, request, url_for

from database.mysql_connection import fetch_all, fetch_one, transaction
from utils import db_msg, log_activity, notify

bp = Blueprint("payments", __name__, url_prefix="/payments")


@bp.route("/")
def index():
    st = request.args.get("status", "")
    sql, args = "SELECT * FROM v_bill_summary WHERE booking_status <> 'Cancelled'", None
    if st:
        sql += " AND payment_status = %s"; args = (st,)
    bills = fetch_all(sql + " ORDER BY bill_id DESC", args)
    history = fetch_all("""SELECT p.payment_id, p.amount, p.method, p.paid_at, bl.booking_id, c.full_name
                           FROM payments p JOIN bills bl ON bl.bill_id = p.bill_id
                           JOIN bookings b ON b.booking_id = bl.booking_id
                           JOIN customers c ON c.customer_id = b.customer_id
                           ORDER BY p.paid_at DESC LIMIT 50""")
    active = fetch_all("""SELECT booking_id, customer_name, room_number FROM v_booking_details
                          WHERE status IN ('Confirmed','Checked-in') ORDER BY booking_id DESC""")
    return render_template("payments.html", bills=bills, history=history, active=active, st=st,
                           services=fetch_all("SELECT * FROM services ORDER BY name"))


@bp.route("/pay", methods=["POST"])
def pay():
    try:
        bill_id, amount = int(request.form["bill_id"]), Decimal(request.form["amount"])
        method = request.form["method"]
        if amount <= 0 or method not in ("Cash", "Card", "UPI"):
            raise ValueError("Enter a positive amount and a valid payment method.")
        with transaction() as cur:
            cur.execute("SELECT booking_id, total_amount FROM bills WHERE bill_id=%s FOR UPDATE", (bill_id,))
            bill = cur.fetchone()
            if not bill:
                raise ValueError("Bill not found.")
            cur.execute("SELECT COALESCE(SUM(amount),0) AS paid FROM payments WHERE bill_id=%s", (bill_id,))
            balance = bill["total_amount"] - cur.fetchone()["paid"]
            if amount > balance:
                raise ValueError(f"Amount exceeds the outstanding balance of Rs. {balance}.")
            cur.execute("INSERT INTO payments(bill_id, amount, method) VALUES(%s,%s,%s)", (bill_id, amount, method))
            cur.execute("SELECT customer_id FROM bookings WHERE booking_id=%s", (bill["booking_id"],))
            cid = cur.fetchone()["customer_id"]
    except InvalidOperation:
        flash("Enter a valid payment amount.", "danger")
    except ValueError as e:
        flash(str(e) if "literal" not in str(e) else "Invalid payment details.", "danger")
    except pymysql.MySQLError as e:
        flash(f"Payment failed (rolled back): {db_msg(e)}", "danger")
    else:
        flash(f"Payment of Rs. {amount} recorded via {method}.", "success")
        log_activity("payment_received", "bill", bill_id, customer_id=cid, details={"amount": amount, "method": method})
        notify(cid, "Payment received", f"We received Rs. {amount} via {method}. Thank you!", "success")
    return redirect(url_for("payments.index"))


@bp.route("/service", methods=["POST"])
def add_service():
    try:
        bid, sid, qty = int(request.form["booking_id"]), int(request.form["service_id"]), int(request.form["quantity"])
        if qty < 1:
            raise ValueError("Quantity must be at least 1.")
        with transaction() as cur:
            cur.execute("SELECT status, customer_id FROM bookings WHERE booking_id=%s FOR UPDATE", (bid,))
            b = cur.fetchone()
            if not b or b["status"] not in ("Confirmed", "Checked-in"):
                raise ValueError("Services can only be added to confirmed or checked-in bookings.")
            cur.execute("""INSERT INTO booking_services(booking_id, service_id, quantity, unit_price)
                           SELECT %s, service_id, %s, price FROM services WHERE service_id=%s
                           ON DUPLICATE KEY UPDATE quantity = quantity + %s""", (bid, qty, sid, qty))
            if cur.rowcount == 0:
                raise ValueError("Service not found.")
            cur.execute("CALL sp_generate_bill(%s)", (bid,))      # re-computes bill incl. tax
    except ValueError as e:
        flash(f"Could not add service: {e}", "danger")
    except pymysql.MySQLError as e:
        flash(db_msg(e), "danger")
    else:
        flash("Service added and bill updated.", "success")
        log_activity("service_added", "booking", bid, customer_id=b["customer_id"], details={"service_id": sid, "qty": qty})
    return redirect(url_for("payments.index"))


@bp.route("/invoice/<int:booking_id>")
def invoice(booking_id):
    b = fetch_one("""SELECT b.*, c.full_name, c.email, c.phone, c.address, r.room_number, rc.name AS category,
                            r.price_per_night
                     FROM bookings b JOIN customers c ON c.customer_id = b.customer_id
                     JOIN rooms r ON r.room_id = b.room_id
                     JOIN room_categories rc ON rc.category_id = r.category_id WHERE b.booking_id=%s""", (booking_id,))
    bill = fetch_one("SELECT * FROM bills WHERE booking_id=%s", (booking_id,))
    if not b or not bill:
        flash("Invoice not available for this booking.", "warning")
        return redirect(url_for("payments.index"))
    services = fetch_all("""SELECT s.name, bs.quantity, bs.unit_price, bs.quantity * bs.unit_price AS amount
                            FROM booking_services bs JOIN services s ON s.service_id = bs.service_id
                            WHERE bs.booking_id=%s""", (booking_id,))
    pays = fetch_all("SELECT * FROM payments WHERE bill_id=%s ORDER BY paid_at", (bill["bill_id"],))
    paid = sum((p["amount"] for p in pays), Decimal(0))
    return render_template("invoice.html", b=b, bill=bill, services=services, pays=pays, paid=paid,
                           nights=(b["check_out_date"] - b["check_in_date"]).days)
