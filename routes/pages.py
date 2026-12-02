from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from database.db import get_active_dataset, get_all_datasets, get_connection
from services.report_service import REPORT_TYPES, generate_report
from .helpers import get_current_user, get_dashboard_context

pages_bp = Blueprint("pages", __name__)


def _date_filters():
    start_m = request.args.get("start_month", "").strip()
    end_m = request.args.get("end_month", "").strip()
    return start_m, end_m


@pages_bp.route("/")
def dashboard():
    start_m, end_m = _date_filters()
    ctx = get_dashboard_context(start_m, end_m)
    return render_template("dashboard.html", active_page="dashboard", **ctx)


@pages_bp.route("/analytics")
def business_analytics():
    start_m, end_m = _date_filters()
    ctx = get_dashboard_context(start_m, end_m)
    return render_template("analytics.html", active_page="analytics", **ctx)


@pages_bp.route("/loss-detection")
def loss_detection():
    start_m, end_m = _date_filters()
    ctx = get_dashboard_context(start_m, end_m)
    return render_template("loss_detection.html", active_page="loss_detection", **ctx)


@pages_bp.route("/products")
def product_performance():
    start_m, end_m = _date_filters()
    ctx = get_dashboard_context(start_m, end_m)
    return render_template("product_performance.html", active_page="products", **ctx)


@pages_bp.route("/expenses")
def expense_analysis():
    start_m, end_m = _date_filters()
    ctx = get_dashboard_context(start_m, end_m)
    return render_template("expense_analysis.html", active_page="expenses", **ctx)


@pages_bp.route("/decision-support")
def decision_support():
    start_m, end_m = _date_filters()
    ctx = get_dashboard_context(start_m, end_m)
    return render_template("decision_support.html", active_page="decision_support", **ctx)


@pages_bp.route("/simulator")
def what_if_simulator():
    ctx = get_dashboard_context()
    return render_template("simulator.html", active_page="simulator", **ctx)


@pages_bp.route("/data-management")
def data_management():
    db_path = current_app.config["DATABASE_PATH"]
    ctx = get_dashboard_context()
    ctx["datasets"] = get_all_datasets(db_path)
    return render_template("data_management.html", active_page="data_management", **ctx)


@pages_bp.route("/reports")
def reports():
    start_m, end_m = _date_filters()
    report_type = request.args.get("type", "performance")
    ctx = get_dashboard_context(start_m, end_m)
    report = generate_report(
        report_type,
        ctx["analytics"],
        ctx["alerts"],
        ctx["recommendations"],
        start_month=start_m or None,
        end_month=end_m or None,
    )
    ctx["report"] = report
    ctx["report_types"] = REPORT_TYPES
    return render_template("reports.html", active_page="reports", **ctx)


@pages_bp.route("/settings", methods=["GET", "POST"])
def settings():
    db_path = current_app.config["DATABASE_PATH"]
    user = get_current_user()
    if request.method == "POST":
        action = request.form.get("action", "profile")
        conn = get_connection(db_path)
        try:
            if action == "profile" and user.get("id"):
                full_name = request.form.get("full_name", "").strip() or user["full_name"]
                business_name = request.form.get("business_name", "").strip() or user["business_name"]
                currency = request.form.get("currency", "₹").strip() or "₹"
                conn.execute(
                    "UPDATE users SET full_name = ?, business_name = ?, currency = ? WHERE id = ?",
                    (full_name, business_name, currency, user["id"]),
                )
                conn.commit()
                flash("Business profile settings updated.", "success")
            elif action == "thresholds" and user.get("id"):
                low_m = float(request.form.get("low_margin_threshold", 12.0))
                disc_t = float(request.form.get("excess_discount_threshold", 20.0))
                exp_t = float(request.form.get("expense_spike_threshold", 20.0))
                rev_t = float(request.form.get("revenue_drop_threshold", 10.0))
                conn.execute(
                    """
                    UPDATE users
                    SET low_margin_threshold = ?, excess_discount_threshold = ?,
                        expense_spike_threshold = ?, revenue_drop_threshold = ?
                    WHERE id = ?
                    """,
                    (low_m, disc_t, exp_t, rev_t, user["id"]),
                )
                conn.commit()
                flash("Loss detection thresholds updated.", "success")
            elif action == "password" and user.get("id"):
                curr_pw = request.form.get("current_password", "")
                new_pw = request.form.get("new_password", "")
                if len(new_pw) < 6:
                    flash("New password must be at least 6 characters.", "danger")
                elif not check_password_hash(user["password_hash"], curr_pw):
                    flash("Current password is incorrect.", "danger")
                else:
                    conn.execute(
                        "UPDATE users SET password_hash = ? WHERE id = ?",
                        (generate_password_hash(new_pw), user["id"]),
                    )
                    conn.commit()
                    flash("Password updated successfully.", "success")
        except ValueError:
            flash("Invalid numeric threshold value provided.", "danger")
        finally:
            conn.close()
        return redirect(url_for("pages.settings"))

    ctx = get_dashboard_context()
    return render_template("settings.html", active_page="settings", **ctx)


@pages_bp.route("/login", methods=["GET", "POST"])
def login():
    db_path = current_app.config["DATABASE_PATH"]
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        conn = get_connection(db_path)
        try:
            user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
            if user and check_password_hash(user["password_hash"], password):
                session["user_id"] = int(user["id"])
                flash(f"Welcome back, {user['full_name']}!", "success")
                return redirect(url_for("pages.dashboard"))
            flash("Invalid username or password.", "danger")
        finally:
            conn.close()
    return render_template("login.html")


@pages_bp.route("/register", methods=["POST"])
def register():
    db_path = current_app.config["DATABASE_PATH"]
    username = request.form.get("username", "").strip()
    full_name = request.form.get("full_name", "").strip()
    email = request.form.get("email", "").strip()
    password = request.form.get("password", "")
    if not username or not full_name or not email or len(password) < 6:
        flash("All fields are required and password must be at least 6 characters.", "danger")
        return redirect(url_for("pages.login"))

    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            "INSERT INTO users (username, full_name, email, password_hash) VALUES (?, ?, ?, ?)",
            (username, full_name, email, generate_password_hash(password)),
        )
        conn.commit()
        session["user_id"] = int(cur.lastrowid)
        flash("Account created and signed in.", "success")
        return redirect(url_for("pages.dashboard"))
    except Exception:
        flash("Username or email already exists.", "danger")
        return redirect(url_for("pages.login"))
    finally:
        conn.close()


@pages_bp.route("/logout")
def logout():
    session.pop("user_id", None)
    flash("You have been signed out.", "info")
    return redirect(url_for("pages.login"))
