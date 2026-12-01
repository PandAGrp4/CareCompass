# CareCompass: blank app for Railway

A minimal Flask backend and React frontend, with PostgreSQL connection code
already included. The homepage runs before a database exists. Your database
teammate only needs to set the connection variable and fill in the marked SQL
query.

This source does not create a database, tables, or sample data. It has not been
merged into your team repository or deployed to your Railway account.

## Files to understand

| File | Purpose |
| --- | --- |
| `app.py` | JSON API for status, connection test, and count; serves the React build. |
| `database.py` | Reads DATABASE_URL, tests PostgreSQL, runs your team's count query. |
| `frontend/` | React + Vite app: connection-test button, specialist input, count result. |
| `requirements.txt` | Flask, PostgreSQL driver, local .env loader, production server. |
| `Dockerfile` | Two-stage build: Node builds the React app, then Flask/Gunicorn serves it. |
| `.env.example` | Empty local configuration template. |
| `.gitignore`, `.dockerignore` | Exclude local packages and credentials. |

## Run locally: Windows + Cursor + Git Bash

Extract the ZIP into a new folder. Open the folder containing app.py in Cursor.
Use Python 3.12 or later and Node.js. Run the backend and frontend in two
terminals.

Terminal 1 — backend:

```bash
python -m venv .venv
source .venv/Scripts/activate
python -m pip install -r requirements.txt
python -m flask --app app run --debug
```

Terminal 2 — frontend:

```bash
cd frontend && npm install && npm run dev
```

Open http://127.0.0.1:5173. You should see CareCompass, a pending database
connection, and a disabled count button. This is the expected blank state.
The Vite dev server proxies `/api` requests to Flask on port 5000. The
connection-test button reports a pending connection until DATABASE_URL is set.
The homepage and /health still work. Stop each server with Ctrl+C.

## Your database teammate: two integration changes

### 1. Configure DATABASE_URL

On Railway, put the app and PostgreSQL in the same project and environment when
possible. In the **app service's Variables tab**, add:

```text
DATABASE_URL=${{Postgres.DATABASE_URL}}
```

Use the actual database service name in place of Postgres; Railway's reference
variable selector can insert the correct reference. Deploy the variable change.
Do not paste a literal connection string into Python, HTML, or GitHub.

For local development, copy .env.example to .env and set DATABASE_URL to the
database's externally accessible DATABASE_PUBLIC_URL. Private Railway hostnames
are for services inside the same project/environment. The database owner must
enable public access if local/external access is needed. .env is ignored by Git.

Railway environment variables take precedence over .env. The Python connection
uses the URL's connection/TLS parameters; use those provided by the database
owner instead of disabling TLS to fix a connection problem.

Click **Test database connection**. This runs SELECT 1 and does not assume any
table names. A successful connection test does not yet demonstrate the required
metric calculated from your database records.

### 2. Set COUNT_SQL in database.py

Find this line near the top:

```python
COUNT_SQL = ""
```

Replace it with a count query for your actual schema. For example, ONLY if
your real table is named studies and its column is named specialist:

```python
COUNT_SQL = "SELECT COUNT(*) FROM studies WHERE specialist = %s"
```

Use your actual table/column names. The query must accept one text value and
return one row containing one non-negative integer. The existing function
supplies the input safely:

```python
cursor.execute(COUNT_SQL, (specialist,))
```

Keep %s unquoted. Do not use f-strings to insert visitor input into SQL.
The input is a value, not a table name. If your schema separates specialists
and studies into tables, write the appropriate JOIN in COUNT_SQL. If rows
represent findings and you need a paper count, use COUNT(DISTINCT study_id)
with your actual identifier rather than counting every finding.

Push the changed database.py and redeploy. Once both DATABASE_URL and COUNT_SQL
are configured, the count button is enabled. Enter a specialist value that
exists in the database and compare the result with a known SQL result. A count
of zero is a valid result. Update the label/input later if your chosen metric
uses a different field.

If your app needs a different calculation, keep the connection helper and
replace get_record_count plus the corresponding app.py/frontend result code.

## Put these files in the team GitHub repository

If you already have a local team checkout, open it and inspect its existing
app files and project instructions first. Start your own branch:

```bash
git remote -v
git status
git switch -c frank-blank-app
```

Copy/adapt these files into the checkout. If app.py, requirements.txt, the
Dockerfile, or README already exists, merge the relevant contents after
reviewing the existing work. Do not run git init inside an existing checkout.
The configuration assumes app.py and Dockerfile are in the repository root.
If you choose a subfolder instead, set Railway's source root accordingly.

Stage the intended source files, inspect, commit, and push:

```bash
git add app.py database.py frontend requirements.txt Dockerfile .env.example .gitignore .dockerignore
git diff --cached
git commit -m "Add blank Flask app with PostgreSQL integration point"
git push -u origin frank-blank-app
```

Open a pull request into the team's deployment branch, usually main. Have a
teammate review and merge it. You need write access to push a team branch;
ownership is not required. Authorizing the Railway GitHub App is a separate
permission and may require the organization's owner. ChatGPT does not need
repository access for your team to merge and deploy this code yourselves.

## Deploy on Railway

1. In the intended Railway project choose New / Add > GitHub Repository.
2. Select the repository and the branch containing the merged app files.
3. Railway should detect the root Dockerfile. Leave any custom start-command
   override unset; the Dockerfile starts Gunicorn on 0.0.0.0 and Railway's PORT.
4. Deploy. DATABASE_URL is optional for the homepage and /health.
5. In the app service choose Settings > Networking > Public Networking >
   Generate Domain. Use the port shown by the running service if prompted.
6. Open the generated HTTPS URL from a signed-out/private browser window.
7. When the database and count query are ready, apply the two integration
   changes above, redeploy, and test a known input.

The GitHub App used by Railway must have access to the source repository.
Its authorization is separate from the ChatGPT GitHub connection. If the
repository is absent, have a permitted organization admin authorize it.

## Endpoints and expected behavior

| Request | Behavior |
| --- | --- |
| GET / | Serves the React app (production build) without contacting PostgreSQL. |
| GET /health | Returns {"status":"ok"}; app health only. |
| GET /api/status | Returns database_configured and query_configured flags. |
| POST /api/test-database | Runs SELECT 1 when a connection is configured. |
| POST /api/count with JSON {"specialist":"<value>"} | Runs COUNT_SQL with the input as a parameter. |

Missing connection settings return HTTP 503 for a database action; a missing
count query returns 501. Invalid input returns 400. Database failures return
503 with a generic message; the logs contain the driver error class/SQLSTATE.
An unexpected result from the count query returns 500. No connection URL is
rendered in the page or returned by /health. For normal startup without the
database, use GET / or GET /health as the deployment check.

## Class submission

This is a blank source skeleton, not a completed database-connected submission.
Before submitting, confirm:

- The public HTTPS app URL opens without a Railway/GitHub login.
- User input goes to the Flask backend.
- The backend calculates the chosen metric from the team's Railway database.
- The displayed result matches a known database example.
- The team repository contains the source matching the deployed app.

Submit the app URL and team repository URL. The database connection URL is a
credential and is different from the app's public HTTPS URL.

## Official references

- Railway Dockerfiles: https://docs.railway.com/builds/dockerfiles
- Railway variables: https://docs.railway.com/variables
- Railway PostgreSQL: https://docs.railway.com/databases/postgresql
- Psycopg connections: https://www.psycopg.org/psycopg3/docs/basic/usage.html
- Parameterized SQL: https://www.psycopg.org/psycopg3/docs/basic/params.html
