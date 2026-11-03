"""Minimal web app. The homepage works before PostgreSQL is configured."""

from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
import psycopg

import database

# Local development uses .env; Railway's environment variables take precedence.
load_dotenv(Path(__file__).with_name(".env"), override=False)

app = Flask(__name__)


@app.route("/", methods=["GET", "POST"])
def home():
    message = None
    result = None
    status_code = 200
    specialist = request.form.get("specialist", "").strip()

    if request.method == "POST":
        action = request.form.get("action", "")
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

    return render_template(
        "index.html",
        database_configured=database.is_configured(),
        query_configured=database.is_query_configured(),
        specialist=specialist,
        message=message,
        result=result,
    ), status_code


@app.get("/health")
def health():
    # Railway can check that the app runs even while database work is pending.
    # This endpoint does not claim that the database or count query is ready.
    return jsonify(status="ok")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
