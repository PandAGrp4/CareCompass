"""Flask backend for the React app and the fitted clustering demonstration."""

from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory
import psycopg

import database
from cluster_model import get_cluster_results

# Local development uses .env; Railway's environment variables take precedence.
load_dotenv(Path(__file__).with_name(".env"), override=False)

FRONTEND_DIST = Path(__file__).parent / "frontend" / "dist"

app = Flask(__name__)


def run_action(action, specialist=""):
    """Run a homepage action and return (payload, http_status)."""
    message = None
    result = None
    status_code = 200

    try:
        if action == "test_database":
            database.test_connection()
            message = "Database connection successful."
        elif action == "count":
            if not specialist or len(specialist) > 120:
                message = "Enter a specialist name of 1 to 120 characters."
                status_code = 400
            else:
                result = database.get_record_count(specialist)
        else:
            message = "Choose one of the available actions."
            status_code = 400
    except database.DatabaseNotConfigured:
        message = "Database connection pending. The app is running."
        status_code = 503
    except database.QueryNotConfigured:
        message = "The database query has not been added yet."
        status_code = 501
    except database.InvalidQueryResult:
        message = "The count query must return one non-negative integer."
        status_code = 500
    except psycopg.Error as error:
        # Do not send the connection string or raw driver error to visitors.
        app.logger.error(
            "Database operation failed: %s; SQLSTATE=%s",
            type(error).__name__,
            error.sqlstate or "unavailable",
        )
        message = "Database request failed. Check the connection and query settings."
        status_code = 503

    return {
        "message": message,
        "result": result,
        "specialist": specialist,
        "database_configured": database.is_configured(),
        "query_configured": database.is_query_configured(),
    }, status_code


@app.get("/api/status")
def api_status():
    # Same as the old homepage GET: report config flags without contacting PostgreSQL.
    return jsonify(
        database_configured=database.is_configured(),
        query_configured=database.is_query_configured(),
    )


@app.get("/api/clusters")
def api_clusters():
    return jsonify(get_cluster_results())


@app.post("/api/test-database")
def api_test_database():
    payload, status_code = run_action("test_database")
    return jsonify(payload), status_code


@app.post("/api/count")
def api_count():
    data = request.get_json(silent=True) or {}
    specialist = str(data.get("specialist") or "").strip()
    payload, status_code = run_action("count", specialist)
    return jsonify(payload), status_code


@app.get("/api/medical-conditions")
def api_medical_conditions():
    try:
        return jsonify(conditions=database.list_medical_conditions())
    except database.DatabaseNotConfigured:
        return jsonify(message="The medical condition list is not configured."), 503
    except psycopg.Error as error:
        app.logger.error(
            "Medical condition lookup failed: %s; SQLSTATE=%s",
            type(error).__name__, error.sqlstate or "unavailable",
        )
        return jsonify(message="The medical condition list could not be loaded."), 503



@app.get("/health")
def health():
    # Railway can check that the app runs even while database work is pending.
    # This endpoint does not claim that the database or count query is ready.
    return jsonify(status="ok")


@app.get("/")
def index():
    index_file = FRONTEND_DIST / "index.html"
    if not index_file.is_file():
        return jsonify(
            message="Frontend build not found. In development, run the Vite dev server."
        ), 404
    return send_from_directory(FRONTEND_DIST, "index.html")


@app.get("/<path:filename>")
def frontend_files(filename):
    if filename == "api" or filename.startswith("api/"):
        return jsonify(message="Not found."), 404
    target = FRONTEND_DIST / filename
    if target.is_file():
        return send_from_directory(FRONTEND_DIST, filename)
    index_file = FRONTEND_DIST / "index.html"
    if index_file.is_file():
        return send_from_directory(FRONTEND_DIST, "index.html")
    return jsonify(
        message="Frontend build not found. In development, run the Vite dev server."
    ), 404


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)

