import pymysql
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from database.mysql_connection import fetch_one
from utils import log_activity

bp = Blueprint("auth", __name__)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        try:
            admin = fetch_one("SELECT * FROM admins WHERE username=%s", (request.form["username"].strip(),))
        except pymysql.MySQLError:
            flash("Cannot reach MySQL. Check config.py and that the database is created.", "danger")
            return render_template("login.html")
        if admin and check_password_hash(admin["password_hash"], request.form["password"]):
            session.clear()
            session.update(admin_id=admin["admin_id"], admin_username=admin["username"], admin_name=admin["full_name"])
            log_activity("admin_login", "admin", admin["admin_id"])
            return redirect(url_for("dashboard"))
        flash("Invalid username or password.", "danger")
    return render_template("login.html")


@bp.route("/logout")
def logout():
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("auth.login"))
