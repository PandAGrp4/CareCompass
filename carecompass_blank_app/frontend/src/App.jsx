import { useEffect, useState } from "react";

export default function App() {
  const [databaseConfigured, setDatabaseConfigured] = useState(false);
  const [queryConfigured, setQueryConfigured] = useState(false);
  const [specialist, setSpecialist] = useState("");
  const [message, setMessage] = useState(null);
  const [result, setResult] = useState(null);
  const [resultSpecialist, setResultSpecialist] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;

    async function loadStatus() {
      try {
        const response = await fetch("/api/status");
        const data = await response.json();
        if (!cancelled) {
          setDatabaseConfigured(Boolean(data.database_configured));
          setQueryConfigured(Boolean(data.query_configured));
        }
      } catch {
        if (!cancelled) {
          setMessage("Could not reach the backend. Is Flask running on port 5000?");
        }
      }
    }

    loadStatus();
    return () => {
      cancelled = true;
    };
  }, []);

  async function testDatabase(event) {
    event.preventDefault();
    setBusy(true);
    setResult(null);
    setResultSpecialist("");
    try {
      const response = await fetch("/api/test-database", { method: "POST" });
      const data = await response.json();
      setMessage(data.message || null);
    } catch {
      setMessage("Could not reach the backend. Is Flask running on port 5000?");
    } finally {
      setBusy(false);
    }
  }

  async function countRecords(event) {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    setResult(null);
    try {
      const response = await fetch("/api/count", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ specialist: specialist.trim() }),
      });
      const data = await response.json();
      setMessage(data.message || null);
      if (data.result != null) {
        setResult(data.result);
        setResultSpecialist(data.specialist || specialist.trim());
      }
    } catch {
      setMessage("Could not reach the backend. Is Flask running on port 5000?");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main>
      <h1>CareCompass</h1>
      <p className="muted">Application skeleton. The web app is running.</p>

      <h2>Database connection</h2>
      {databaseConfigured ? (
        <p>Connection configured. Test it below.</p>
      ) : (
        <p>Connection pending.</p>
      )}
      <form onSubmit={testDatabase}>
        <button type="submit" disabled={busy}>
          Test database connection
        </button>
      </form>

      <h2>Backend calculation</h2>
      {!queryConfigured && (
        <p className="muted">Your team's count query is pending.</p>
      )}
      <form onSubmit={countRecords}>
        <label htmlFor="specialist">Specialist</label>
        <input
          id="specialist"
          name="specialist"
          type="text"
          value={specialist}
          onChange={(event) => setSpecialist(event.target.value)}
          placeholder="e.g. Optometrist"
          maxLength={120}
          required
        />
        <button type="submit" disabled={!databaseConfigured || !queryConfigured || busy}>
          Count matching records
        </button>
      </form>

      {message && (
        <p className="message" role="status">
          {message}
        </p>
      )}
      {result != null && (
        <p className="message" role="status">
          Matching records for {resultSpecialist}:{" "}
          <strong id="record-count">{result}</strong>
        </p>
      )}
    </main>
  );
}
