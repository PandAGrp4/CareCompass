FROM node:22-alpine AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS inputs
WORKDIR /spec
COPY input_contract.py ./
COPY ["diabities model/", "./diabities model/"]
RUN python input_contract.py

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt pypdf
COPY app.py database.py validation.py care_plan.py research_recommendations.py cluster_model.py fitted_model.json demo_records.json ./
COPY geocoding.py results_recovery.py migrate_results_access.py nearby_doctors.py ./
COPY reset_pilot_patients_once.py ./
COPY migrate_intake.py migrate_research_standard.py export_research_audit.py extract_new_research_preview.py extract_fulltext_research_preview.py input_contract.py model_inputs.py specialist_clusters.py ./
COPY migrate_location.py ./
COPY --from=inputs /spec/input_contract.json ./
COPY --from=frontend /frontend/dist ./frontend/dist
CMD ["sh", "-c", "python migrate_intake.py && python migrate_research_standard.py && python migrate_location.py && python migrate_results_access.py && python reset_pilot_patients_once.py && exec gunicorn --bind 0.0.0.0:${PORT:-8000} app:app"]
