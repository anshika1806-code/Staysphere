import pymysql
from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import generate_password_hash

from config import Config
from database.mongodb_connection import get_mongo
from database.mysql_connection import close_db, execute, fetch_all, fetch_one
from utils import mongo_safe, retry_outbox


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    app.teardown_appcontext(close_db)

    from routes import auth, bookings, customers, guest_requests, payments, reports, reviews, rooms
    for module in (auth, rooms, customers, bookings, payments, reviews, guest_requests, reports):
        app.register_blueprint(module.bp)

    @app.before_request
    def require_login():
        if request.endpoint in (None, "static", "auth.login"):
            return
        if "admin_id" not in session:
            return redirect(url_for("auth.login"))

    @app.route("/")
    def dashboard():
        stats = fetch_one("""SELECT
            (SELECT COUNT(*) FROM rooms) AS total_rooms,
            (SELECT COUNT(*) FROM rooms WHERE status='Available') AS available_rooms,
            (SELECT COUNT(*) FROM rooms WHERE status='Occupied') AS occupied_rooms,
            (SELECT COUNT(*) FROM customers) AS total_customers,
            (SELECT COUNT(*) FROM bookings) AS total_bookings,
            (SELECT COALESCE(SUM(amount),0) FROM payments) AS total_revenue,
            (SELECT COUNT(*) FROM sync_outbox WHERE status='Pending') AS pending_sync""")
        rev = fetch_all("SELECT month, revenue FROM v_monthly_revenue ORDER BY month DESC LIMIT 12")[::-1]
        status_counts = fetch_all("SELECT status, COUNT(*) AS n FROM bookings GROUP BY status")
        recent = fetch_all("SELECT * FROM v_booking_details ORDER BY booking_id DESC LIMIT 8")

        def mongo_part():
            db = get_mongo()
            agg = list(db.customer_reviews.aggregate(
                [{"$group": {"_id": None, "avg": {"$avg": "$rating"}, "n": {"$sum": 1}}}]))
            return {"avg": round(agg[0]["avg"], 2) if agg else 0, "reviews": agg[0]["n"] if agg else 0,
                    "open_requests": db.guest_requests.count_documents({"status": {"$ne": "Resolved"}}),
                    "unread": db.notifications.count_documents({"read": False})}
        mongo = mongo_safe(mongo_part, {})
        return render_template("dashboard.html", stats=stats, mongo=mongo, recent=recent,
                               rev_labels=[r["month"] for r in rev],
                               rev_values=[float(r["revenue"]) for r in rev],
                               st_labels=[s["status"] for s in status_counts],
                               st_values=[s["n"] for s in status_counts])

    @app.route("/sync/retry", methods=["POST"])
    def sync_retry():
        flash(f"Replayed {retry_outbox()} pending MongoDB operation(s) from the MySQL outbox.", "info")
        return redirect(url_for("dashboard"))

    with app.app_context():
        try:   # create default admin on first run (password hashed with werkzeug)
            if not fetch_one("SELECT admin_id FROM admins LIMIT 1"):
                execute("INSERT INTO admins(username,password_hash,full_name) VALUES(%s,%s,%s)",
                        (Config.DEFAULT_ADMIN_USER, generate_password_hash(Config.DEFAULT_ADMIN_PASS),
                         "Hotel Administrator"))
                print(f"[StaySphere] Default admin created: {Config.DEFAULT_ADMIN_USER} / {Config.DEFAULT_ADMIN_PASS}")
        except pymysql.MySQLError as e:
            print("[StaySphere] WARNING: MySQL not ready ->", e)
        finally:
            close_db()
    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True, port=5000)
