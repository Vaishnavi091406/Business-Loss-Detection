import os
from flask import Flask

from config import Config
from database.db import get_active_dataset, init_db, seed_default_user
from routes import api_bp, pages_bp
from routes.helpers import compute_and_persist_analysis, get_user_thresholds
from services.data_processor import load_sample_dataset


def create_app(test_config: dict | None = None) -> Flask:
    """Application factory for the Business Loss Detection & Decision Support System."""
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    db_path = app.config["DATABASE_PATH"]

    init_db(db_path)
    user_id = seed_default_user(db_path)

    # Auto-load fictional demonstration dataset on first startup if DB has no active dataset
    if not app.config.get("SKIP_SAMPLE_SEED", False):
        if not get_active_dataset(db_path) and os.path.exists(app.config["SAMPLE_DATA_PATH"]):
            dataset_id = load_sample_dataset(db_path, app.config["SAMPLE_DATA_PATH"], user_id=user_id)
            compute_and_persist_analysis(
                db_path,
                dataset_id,
                get_user_thresholds({}),
                persist=True,
            )

    app.register_blueprint(pages_bp)
    app.register_blueprint(api_bp)

    @app.errorhandler(413)
    def file_too_large(_err):
        return {"error": "Uploaded file exceeds the 16 MB size limit."}, 413

    return app


if __name__ == "__main__":
    application = create_app()
    application.run(host="127.0.0.1", port=5000, debug=False)
