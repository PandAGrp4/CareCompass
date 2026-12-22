"""Flask backend for the React app and the fitted clustering demonstration."""

import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory, session
import psycopg

import database
from geocoding import geocode_intake
from research_recommendations import build_research_informed_care_plan
from model_inputs import prepare_inputs
from specialist_clusters import cluster_report
from cluster_model import get_cluster_results
from validation import ValidationError, birth_date_bounds, validate_intake, validate_survey

# Local development uses .env; Railway's environment variables take precedence.
load_dotenv(Path(__file__).with_name(".env"), override=False)

FRONTEND_DIST = Path(__file__).parent / "frontend" / "dist"

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("CARECOMPASS_SESSION_SECRET"),
    SESSION_COOKIE_SECURE=bool(os.environ.get("RAILWAY_ENVIRONMENT_ID")),
    SESSION_COOKIE_SAMESITE="Lax",
)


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
    bounds = birth_date_bounds()
    try:
        conditions = database.list_medical_conditions()
    except database.DatabaseNotConfigured:
        conditions = database.fallback_medical_conditions()
    except psycopg.Error as error:
        app.logger.error(
            "Medical condition lookup failed: %s; SQLSTATE=%s",
            type(error).__name__, error.sqlstate or "unavailable",
        )
        return jsonify(
            message="The medical condition list could not be loaded.",
            conditions=database.fallback_medical_conditions(),
            birth_date_bounds=bounds,
        ), 200, {"Cache-Control": "no-store"}

    return jsonify(
        conditions=conditions,
        birth_date_bounds=bounds,
    ), 200, {"Cache-Control": "no-store"}


@app.post("/api/patients")
def api_create_patient():
    try:
        data = validate_intake(request.get_json(silent=True))
        if data["medical_condition"] not in database.list_medical_conditions():
            raise ValidationError({
                "medical_condition": "Select a medical condition from the list.",
            })
        if not app.secret_key:
            app.logger.error("Patient session signing is not configured.")
            return jsonify(message="Patient intake is not configured."), 503
        patient_id = database.create_patient(data)
        session["patient_id"] = patient_id
        # The intake record is saved first. Third-party location outages never
        # prevent registration, survey completion, or care recommendations.
        consented = bool(data.get("location_geocoding_consent"))
        location = {"home": None, "preferred": None,
                    "preferred_entered": bool(data.get("preferred_search_location")),
                    "consented": consented}
        try:
            if consented:
                location = {**geocode_intake(data), "consented": True}
            database.save_patient_geocodes(patient_id, location)
        except Exception as error:
            # Location is an optional enrichment after intake is committed;
            # a vendor error must never turn an already-saved intake into HTTP 500.
            # Do not log the patient address, response, or geocoding API keys.
            app.logger.warning("Unable to save location: %s", type(error).__name__)
        return jsonify(
            patient_id=str(patient_id),
            bmi=float(data["bmi"]) if data["bmi"] is not None else None,
            geocoding={
                "home": location["home"].as_public_dict() if location["home"] else None,
                "preferred": location["preferred"].as_public_dict() if location["preferred"] else None,
                "preferred_entered": location["preferred_entered"],
            },
        ), 201, {"Cache-Control": "no-store"}
    except ValidationError as error:
        return jsonify(message="Please correct the intake information.", errors=error.errors), 400
    except database.DatabaseNotConfigured:
        return jsonify(message="CareCompass can't save this yet because the patient database is not connected."), 503
    except psycopg.Error as error:
        app.logger.error(
            "Patient creation failed: %s; SQLSTATE=%s",
            type(error).__name__, error.sqlstate or "unavailable",
        )
        return jsonify(message="The intake could not be saved. Please try again."), 503


@app.get("/api/patients/<int:patient_id>/location")
def api_patient_location(patient_id):
    """Location information is accessible only within the signed intake session."""
    if session.get("patient_id") != patient_id:
        return jsonify(message="Patient session required."), 403
    try:
        return jsonify(database.get_patient_geocode_status(patient_id)), 200, {"Cache-Control": "no-store"}
    except database.PatientNotFound:
        return jsonify(message="Patient not found."), 404
    except (database.DatabaseNotConfigured, psycopg.Error):
        app.logger.warning("Patient location could not be loaded")
        return jsonify(message="Location information unavailable."), 503


@app.post("/api/patients/<int:patient_id>/survey")
def api_save_patient_survey(patient_id):
    if session.get("patient_id") != patient_id:
        return jsonify(message="Please complete intake in this browser before submitting the survey."), 403
    try:
        data = validate_survey(request.get_json(silent=True))
        intake = database.get_input_context(patient_id)
        inputs = prepare_inputs(intake, data)
        # Keep model vectors on the server; clusters are context, not risk scores.
        readiness = {
            "version": inputs["version"],
            "prepared": list(inputs["prepared"]),
            "skipped": inputs["skipped"],
        }
        report = cluster_report(inputs)
        recommendations = build_research_informed_care_plan(data, intake, report)
        database.save_patient_survey(patient_id, data)
        return (
            jsonify(patient_id=str(patient_id), status="saved", recommendations=recommendations,
                    input_readiness=readiness, cluster_report=report),
            201,
            {"Cache-Control": "no-store"},
        )
    except ValidationError as error:
        return jsonify(message="Please correct the survey responses.", errors=error.errors), 400
    except database.PatientNotFound:
        return jsonify(message="Patient record not found. Please complete intake first."), 404
    except database.DatabaseNotConfigured:
        return jsonify(message="CareCompass can't save this yet because the patient database is not connected."), 503
    except psycopg.errors.UniqueViolation:
        return jsonify(message="A survey has already been saved for this patient."), 409
    except psycopg.Error as error:
        app.logger.error(
            "Survey save failed: %s; SQLSTATE=%s",
            type(error).__name__, error.sqlstate or "unavailable",
        )
        return jsonify(message="The survey could not be saved. Please try again."), 503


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
