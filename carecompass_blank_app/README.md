# CareCompass: v1 clustering app

A Flask backend and React/Vite frontend that show the cluster assignment for
29 fixed public-use NHANES study records. The backend applies the saved model;
it never fits a model or connects to the database to calculate these results.

The homepage shows all five model inputs, each record's assigned group,
and the corresponding eye-health information choice. G1/G2 receive standard
information; G3 receives enhanced information. These are exploratory relative
risk-factor profiles, not diagnoses or disease probabilities.

## Files

| File | Purpose |
| --- | --- |
| `fitted_model.json` | Saved centroids, original scaling/encoding, and group/decision mapping. |
| `demo_records.json` | The 29 fixed input records; contains no precomputed assignments. |
| `cluster_model.py` | Applies preprocessing and selects the nearest saved centroid. |
| `app.py` | Exposes `GET /api/clusters` and serves the React production build. |
| `frontend/` | React page, cluster filter, and loading/error states. |
| `database.py` | Existing database helpers, preserved independently of this demo. |
| `Dockerfile` | Builds React, then runs Flask with Gunicorn. |

## Run locally

Use Python 3.12+ and Node.js 22+. Clone this team repository and open
`carecompass_blank_app` in Cursor.

Backend terminal (Windows PowerShell):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m flask --app app run --debug
```

Frontend terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open the local URL Vite prints, normally http://localhost:5173.
Vite forwards `/api` requests to Flask on port 5000. No database settings
are required. On macOS/Linux use `.venv/bin/python` for the backend commands.

To build the production frontend, run `npm run build` inside `frontend`.
Flask then serves that build at `/`.

## API and deployment

- `GET /api/clusters` calculates assignments from the fixed input records and
  fitted model, returning all records, group totals, and model provenance.
- `GET /health` checks whether the app is running.
- The existing database endpoints remain available, but the cluster page does
  not call them.

Railway uses the existing app service, repository branch `main`, and source root
`/carecompass_blank_app`. The Dockerfile includes the fitted artifact and sample
inputs. Deploying this app requires no database changes.

## Model provenance

The artifact and records come from
[FrankZhao111/Group_Model_V1 at a237462](https://github.com/FrankZhao111/Group_Model_V1/tree/a237462813df1becad9892e59516f31db5ca8531):
`outputs/model.json` and `CareCompass_EyeRisk_29_Patients.csv`.

The four continuous inputs retain their fitted means and scales. Recorded sex
uses the original Female=0/Male=1 encoding without standardization. Raw centroid
indices map as 1 → G1, 2 → G2, and 0 → G3. Training and evaluation code stays in
the source model repository; it is not included in this app.

