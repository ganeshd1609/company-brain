import { useEffect, useState } from "react";

const messages = {
  ingestion_failures: "Files failed in the latest import. Check the sample documents and rerun ingestion.",
  stalled_approvals: "Approvals waiting at least 12 hours. Open Reviews before they expire.",
  failed_steps: "Failed sandbox steps. Check the failure before retrying.",
  uncertain_steps: "Uncertain outcomes. A different manager must reconcile each receipt.",
};

export default function Operations({ request }) {
  const [report, setReport] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    async function poll() {
      try {
        const result = await request("/api/operations", { signal: controller.signal });
        if (!controller.signal.aborted) {
          setReport(result);
          setError("");
        }
      } catch (err) {
        if (!controller.signal.aborted) setError(err.message);
      }
    }
    poll();
    const timer = setInterval(poll, 60000);
    return () => { controller.abort(); clearInterval(timer); };
  }, [request]);
  if (error) return <p role="alert" className="error-banner">{error}</p>;
  if (!report) return <p>Checking services…</p>;
  const { services, alerts } = report;
  return <div className="review-grid">
    <section className="panel review-detail">
      <h2>{report.ready ? "Services ready" : "Service interruption"}</h2>
      <dl>
        <dt>API</dt><dd>Connected</dd>
        <dt>PostgreSQL and migrations</dt><dd>{services.postgres ? "Ready" : "Check database and migrations"}</dd>
        <dt>Neo4j</dt><dd>{services.neo4j ? "Ready" : "Order graph unavailable"}</dd>
        <dt>Review storage</dt><dd>{services.reviews ? "Writable" : "Unavailable"}</dd>
        <dt>External embeddings</dt><dd>{report.embeddings_configured ? "Configured" : "Disabled"}</dd>
        <dt>Workflow changes</dt><dd>{report.workflows_enabled ? "Enabled" : "Paused"}</dd>
      </dl>
    </section>
    <section className="panel review-detail">
      <h2>Operational alerts</h2>
      {alerts.ingestion_failures === null && <p>Import status unavailable or incomplete.</p>}
      {Object.entries(messages).map(([key, message]) => alerts[key] > 0 ?
        <p role="alert" key={key}><strong>{alerts[key]}</strong> · {message}</p> : null)}
      {report.ready && Object.values(alerts).every((v) => v === 0) && <p>No outstanding alerts.</p>}
    </section>
  </div>;
}
