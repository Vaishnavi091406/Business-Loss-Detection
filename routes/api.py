import json
import os
import uuid
from flask import Blueprint, Response, current_app, jsonify, request
from werkzeug.utils import secure_filename

from database.db import get_active_dataset, get_connection, set_active_dataset
from services.analytics_engine import get_records_dataframe
from services.data_processor import inspect_csv, load_sample_dataset, process_and_store_csv
from services.report_service import export_report_csv, export_report_pdf, generate_report
from services.simulator import run_what_if_simulation
from .helpers import (
    compute_and_persist_analysis,
    get_current_user,
    get_dashboard_context,
    get_user_thresholds,
)

api_bp = Blueprint("api", __name__, url_prefix="/api")


def _allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in current_app.config["ALLOWED_EXTENSIONS"]


@api_bp.route("/health")
def health():
    return jsonify({"status": "ok"})


@api_bp.route("/dashboard-data")
def dashboard_data():
    start_m = request.args.get("start_month") or None
    end_m = request.args.get("end_month") or None
    ctx = get_dashboard_context(start_m, end_m)
    return jsonify(
        {
            "analytics": ctx["analytics"],
            "alerts": ctx["alerts"],
            "recommendations": ctx["recommendations"],
            "dataset": ctx["dataset"],
        }
    )


@api_bp.route("/upload/preview", methods=["POST"])
def upload_preview():
    if "file" not in request.files:
        return jsonify({"error": "No file part in request."}), 400
    file = request.files["file"]
    if not file or not file.filename:
        return jsonify({"error": "No file selected."}), 400
    if not _allowed_file(file.filename):
        return jsonify({"error": "Invalid file type. Only .csv files are allowed."}), 400

    upload_dir = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_dir, exist_ok=True)
    temp_name = f"preview_{uuid.uuid4().hex[:8]}_{secure_filename(file.filename)}"
    temp_path = os.path.join(upload_dir, temp_name)
    file.save(temp_path)
    try:
        info = inspect_csv(temp_path)
        info["temp_token"] = temp_name
        info["original_filename"] = file.filename
        return jsonify(info)
    except Exception as exc:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        return jsonify({"error": str(exc)}), 400


@api_bp.route("/upload/process", methods=["POST"])
def upload_process():
    db_path = current_app.config["DATABASE_PATH"]
    upload_dir = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_dir, exist_ok=True)

    user = get_current_user()
    thresholds = get_user_thresholds(user)

    # Support either multipart upload directly or staged temp_token
    if "file" in request.files and request.files["file"].filename:
        file = request.files["file"]
        if not _allowed_file(file.filename):
            return jsonify({"error": "Invalid file type. Only .csv files are allowed."}), 400
        original_filename = file.filename
        temp_path = os.path.join(upload_dir, f"proc_{uuid.uuid4().hex[:8]}_{secure_filename(original_filename)}")
        file.save(temp_path)
        custom_mapping = None
        if request.form.get("mapping"):
            custom_mapping = json.loads(request.form["mapping"])
    else:
        payload = request.get_json(silent=True) or {}
        token = os.path.basename(payload.get("temp_token", ""))
        original_filename = payload.get("original_filename", "uploaded.csv")
        custom_mapping = payload.get("mapping")
        if not token:
            return jsonify({"error": "No file or upload token provided."}), 400
        temp_path = os.path.join(upload_dir, token)
        if not os.path.exists(temp_path):
            return jsonify({"error": "Uploaded preview session expired. Please re-upload the file."}), 400

    try:
        res = process_and_store_csv(
            db_path=db_path,
            file_path=temp_path,
            original_filename=original_filename,
            user_id=user.get("id"),
            custom_mapping=custom_mapping,
        )
        analytics, alerts, recs = compute_and_persist_analysis(
            db_path, res["dataset_id"], thresholds, persist=True
        )
        res["alerts_count"] = len(alerts)
        res["recommendations_count"] = len(recs)
        res["net_profit"] = analytics["kpis"]["net_profit"]
        return jsonify(res)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400
    finally:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass


@api_bp.route("/datasets/<int:dataset_id>/activate", methods=["POST"])
def activate_dataset(dataset_id: int):
    db_path = current_app.config["DATABASE_PATH"]
    user = get_current_user()
    thresholds = get_user_thresholds(user)
    set_active_dataset(db_path, dataset_id)
    compute_and_persist_analysis(db_path, dataset_id, thresholds, persist=True)
    return jsonify({"status": "activated", "dataset_id": dataset_id})


@api_bp.route("/datasets/load-sample", methods=["POST"])
def load_sample():
    db_path = current_app.config["DATABASE_PATH"]
    sample_path = current_app.config["SAMPLE_DATA_PATH"]
    user = get_current_user()
    thresholds = get_user_thresholds(user)
    dataset_id = load_sample_dataset(db_path, sample_path, user_id=user.get("id"))
    compute_and_persist_analysis(db_path, dataset_id, thresholds, persist=True)
    return jsonify({"status": "loaded", "dataset_id": dataset_id})


@api_bp.route("/simulate", methods=["POST"])
def simulate():
    db_path = current_app.config["DATABASE_PATH"]
    dataset = get_active_dataset(db_path)
    if not dataset:
        return jsonify({"error": "No active dataset available for simulation."}), 400

    payload = request.get_json(silent=True) or {}
    try:
        price_chg = float(payload.get("price_change_pct", 0.0))
        cost_red = float(payload.get("cost_reduction_pct", 0.0))
        vol_chg = float(payload.get("volume_change_pct", 0.0))
        opex_red = float(payload.get("opex_reduction_pct", 0.0))
        product_filter = payload.get("product_filter", "ALL")
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid simulation parameters."}), 400

    df = get_records_dataframe(db_path, dataset["id"])
    result = run_what_if_simulation(
        df,
        price_change_pct=price_chg,
        cost_reduction_pct=cost_red,
        volume_change_pct=vol_chg,
        opex_reduction_pct=opex_red,
        product_filter=product_filter,
    )
    return jsonify(result)


@api_bp.route("/reports/export/<fmt>")
def export_report(fmt: str):
    report_type = request.args.get("type", "performance")
    start_m = request.args.get("start_month") or None
    end_m = request.args.get("end_month") or None
    ctx = get_dashboard_context(start_m, end_m)
    report = generate_report(
        report_type,
        ctx["analytics"],
        ctx["alerts"],
        ctx["recommendations"],
        start_month=start_m,
        end_month=end_m,
    )

    if fmt == "csv":
        data = export_report_csv(report)
        return Response(
            data,
            mimetype="text/csv",
            headers={"Content-Disposition": f"attachment; filename={report_type}_report.csv"},
        )
    if fmt == "pdf":
        data = export_report_pdf(report)
        return Response(
            data,
            mimetype="application/pdf",
            headers={"Content-Disposition": f"attachment; filename={report_type}_report.pdf"},
        )
    return jsonify({"error": "Unsupported export format."}), 400
