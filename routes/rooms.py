import pymysql
from flask import Blueprint, flash, redirect, render_template, request, url_for

from database.mysql_connection import execute, fetch_all
from utils import db_msg, log_activity

bp = Blueprint("rooms", __name__, url_prefix="/rooms")


@bp.route("/")
def index():
    q, cat, st = (request.args.get(k, "").strip() for k in ("q", "category", "status"))
    sql = """SELECT r.*, rc.name AS category FROM rooms r
             JOIN room_categories rc ON rc.category_id = r.category_id WHERE 1=1"""
    args = []
    if q:
        sql += " AND (r.room_number LIKE %s OR r.description LIKE %s)"
        args += [f"%{q}%"] * 2
    if cat:
        sql += " AND rc.name = %s"; args.append(cat)
    if st:
        sql += " AND r.status = %s"; args.append(st)
    sql += " ORDER BY r.room_number"
    return render_template("rooms.html", rooms=fetch_all(sql, args),
                           categories=fetch_all("SELECT * FROM room_categories"), q=q, cat=cat, st=st)


def _values(f):
    return (f["room_number"].strip(), f["category_id"], f["price_per_night"], f["capacity"],
            f["description"].strip(), f["status"])


@bp.route("/add", methods=["POST"])
def add():
    try:
        rid = execute("""INSERT INTO rooms(room_number,category_id,price_per_night,capacity,description,status)
                         VALUES(%s,%s,%s,%s,%s,%s)""", _values(request.form))
        log_activity("room_added", "room", rid)
        flash("Room added.", "success")
    except pymysql.MySQLError as e:
        flash(f"Could not add room: {db_msg(e)}", "danger")
    return redirect(url_for("rooms.index"))


@bp.route("/update/<int:rid>", methods=["POST"])
def update(rid):
    try:
        execute("""UPDATE rooms SET room_number=%s, category_id=%s, price_per_night=%s, capacity=%s,
                   description=%s, status=%s WHERE room_id=%s""", _values(request.form) + (rid,))
        log_activity("room_updated", "room", rid)
        flash("Room updated.", "success")
    except pymysql.MySQLError as e:
        flash(f"Could not update room: {db_msg(e)}", "danger")
    return redirect(url_for("rooms.index"))


@bp.route("/delete/<int:rid>", methods=["POST"])
def delete(rid):
    try:
        execute("DELETE FROM rooms WHERE room_id=%s", (rid,))
        log_activity("room_deleted", "room", rid)
        flash("Room deleted.", "success")
    except pymysql.IntegrityError:
        flash("This room has booking history and cannot be deleted. Set it to Maintenance instead.", "warning")
    except pymysql.MySQLError as e:
        flash(db_msg(e), "danger")
    return redirect(url_for("rooms.index"))
