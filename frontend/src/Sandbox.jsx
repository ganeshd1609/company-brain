import { useState } from "react";

const steps = {
  refund_service: "refund",
  ticket_service: "ticket update",
  notification_service: "notification",
};

export default function Sandbox({ item, actor, busy, simulate }) {
  const { state, revision, next_tool, receipts, history } = item.run;
  const owner = item.owner === actor.name;
  const [scenario, setScenario] = useState("normal");
  const cancelled = state === "cancelled";
  const eligible = ["approved", "eligible"].includes(item.state);
  const verb = cancelled ? "Resume" : state === "failed" ? "Retry" : "Simulate";

  function submit(action) {
    const command = { action, revision };
    if (eligible && ["advance", "resume"].includes(action)) command.scenario = scenario;
    setScenario("normal");
    simulate(command);
  }

  return <section className="sandbox-run" aria-label="Refund sandbox">
    <h3>Refund sandbox</h3>
    <p>Each step creates a local simulation only. No money moves, tickets change or messages leave this workspace.</p>
    <p role="status"><strong>{state.replaceAll("_", " ")} · {receipts.length}/3</strong>
      {next_tool && " · Next step — " + steps[next_tool]}</p>
    {receipts.map((receipt) => <div key={receipt.tool}><code>{receipt.reference}</code></div>)}
    {history.length > 0 && <p>{history.at(-1).detail}</p>}
    {state === "uncertain" ? (
      !owner && actor.role === "manager" ?
        <button className="button button-primary" disabled={busy} onClick={() => submit("reconcile")}>
          Reconcile receipt
        </button> :
        <p>A manager other than the plan owner must open this order under All plans and reconcile the receipt.</p>
    ) : owner && next_tool && <>
      {eligible && <label>Test scenario
        <select disabled={busy} value={scenario} onChange={(event) => setScenario(event.target.value)}>
          <option value="normal">Normal response</option>
          <option value="fail">Fail before saving</option>
          <option value="timeout">Timeout</option>
          <option value="lost_response">Lose response after saving</option>
        </select>
      </label>}
      <div className="review-actions">
        <button className="button button-primary" disabled={busy}
          onClick={() => submit(cancelled ? "resume" : "advance")}>
          {eligible ? verb + " " + steps[next_tool] : "Check sandbox gate"}
        </button>
        {!cancelled && eligible && <button className="button button-secondary" disabled={busy}
          onClick={() => submit("cancel")}>Cancel run</button>}
      </div>
    </>}
    {history.length > 0 && <details>
      <summary>Sandbox history ({revision})</summary>
      <ol className="review-history">{history.map((event) =>
        <li key={event.revision}><strong>{event.action} / {steps[event.tool]} / {event.state}</strong>
          <small>{event.actor} ({event.role}) · {new Date(event.at * 1000).toLocaleString()}</small>
          {event.detail}</li>)}</ol>
    </details>}
  </section>;
}
