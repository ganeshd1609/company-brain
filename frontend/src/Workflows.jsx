import { useEffect, useState } from "react";
import "./Workflows.css";

const root = "/api/workflows";
const label = (value) => value.replaceAll("_", " ");
const post = (data) => ({ method: "POST", body: JSON.stringify(data) });
const routes = ["Tier 1 support", "Tier 2 support", "Customer Operations Manager"];
const sales = ["Sales Representative", "Sales Manager", "Regional Sales Director"];

function DemoReview({ policy, actor, decide, busy }) {
  const pending = policy.state === "pending";
  const own = policy.history.at(-1)?.actor === actor.name;
  const send = (action) => decide({ action, digest: policy.digest, revision: policy.revision });
  return <section className="demo-policy">
    <strong>Training policy · {label(policy.state)}</strong>
    <details>
      <summary>Read policy and review history</summary>
      <div className="policy-text">{policy.document}</div>
      <ol>{policy.history.map((event) => <li key={event.reference}>
        {label(event.state)} · {event.actor} · {new Date(event.at * 1000).toLocaleString()}
      </li>)}</ol>
    </details>
    {pending && own && <p>A different manager must review this submission in Workflows → Onboarding.</p>}
    {pending && !own && <div className="review-actions">
      <button type="button" className="button button-primary" disabled={busy} onClick={() => send("approve")}>Approve for demo</button>
      <button type="button" className="button button-secondary" disabled={busy} onClick={() => send("reject")}>Reject policy</button>
    </div>}
    {["draft", "rejected"].includes(policy.state) &&
      <button type="button" className="button button-secondary" disabled={busy} onClick={() => send("submit")}>Submit HR policy for review</button>}
  </section>;
}

function Exercise({ run, busy, result, policy, actor, decide }) {
  const [mode, setMode] = useState("Complaint");
  return <form className="panel" onSubmit={(e) => {
    e.preventDefault();
    run(Object.fromEntries(new FormData(e.currentTarget)));
  }}>
    <span className="eyebrow">Simulation only</span>
    <h2>Policy check</h2>
    <label htmlFor="workflow-mode">Workflow</label><select id="workflow-mode" value={mode} onChange={(e) => setMode(e.target.value)}>
      <option>Complaint</option><option>Discount</option><option>Onboarding</option>
    </select>
    <div key={mode}>
      {mode === "Onboarding" ? <>
        <p>{policy.mode === "demo" ? "Synthetic HR policy " : policy.mode === "configured" ? "Configured HR policy " : ""}
          {policy.label} · Use sample records only.</p>
        {policy.mode === "demo" && <DemoReview policy={policy} actor={actor} decide={decide} busy={busy} />}
        <label>Employee ID<input required name="employee_id" defaultValue="EMP-001" /></label>
        <label>Department<input required name="department" defaultValue="Customer Operations" /></label>
        <label>Start date<input required name="start_date" type="date" /></label>
      </> : <>
        {mode === "Complaint" ? <>
          <label>Sample ticket<select name="ticket_id"><option>TKT-5003</option><option>TKT-5004</option></select></label>
          <label>Test severity<select name="severity" defaultValue="medium">
            <option>low</option><option>medium</option><option>high</option>
          </select></label>
        </> : <label>Discount (%)<input name="percent" required type="number" min="0.01" max="100" step="0.01" defaultValue="15" /></label>}
        <label>Proposed route<select name="proposed_route">
          {(mode === "Complaint" ? routes : sales).map((role) => <option key={role}>{role}</option>)}
        </select></label>
      </>}
    </div>
    <button disabled={busy || (mode === "Onboarding" && (policy.mode === "blocked" || (policy.mode === "demo" && policy.state !== "approved_for_demo")))} className="button button-primary">{mode === "Onboarding" ? "Create sample tasks" : "Check route"}</button>
    {result && <div role="status">
      <strong>Last simulation · {label(result.state)}</strong>
      <p>{result.policy} {result.required_route && " / Required route — " + result.required_route}</p>
      {result.tasks?.map((task) => <div key={task}>{task}</div>)}
    </div>}
  </form>;
}

function Diff({ diff }) {
  return Object.entries(diff).map(([key, change]) =>
    <div key={key}><strong>{label(key)}</strong>
      {["before", "after"].map((side) => <div key={side}>
        {side} · {Array.isArray(change[side]) ?
          change[side].map((v) => v.name || v).join(" → ") || "None" : change[side]}
      </div>)}
    </div>);
}

function Release({ data, actor, submit, busy, draft }) {
  const { history, active, pending, baseline } = data;
  const send = (action, fields = {}) => submit({ action, revision: data.revision, ...fields });
  const versions = [{ revision: 0, snapshot: baseline }, ...history.filter((h) => h.state === "published")];
  const retired = active.status === "retired";
  return <>
    <p>Current version {active.version} · {active.status}</p>
    {pending ? <>
      <h3>Review {pending.action} by {pending.actor}</h3>
      <Diff diff={pending.diff} />
      {actor.name === pending.actor ? <p>Waiting for another manager to review.</p> :
        <div className="review-actions">
          <button className="button button-primary" disabled={busy} onClick={() => send("publish")}>Publish change</button>
          <button className="button button-secondary" disabled={busy} onClick={() => send("reject")}>Reject change</button>
        </div>}
    </> : <>
      {!retired && <form onSubmit={(e) => {
        e.preventDefault();
        send("propose", Object.fromEntries(new FormData(e.currentTarget)));
      }}>
        <label>Additional manual step<input name="step" maxLength={160} defaultValue={draft} /></label>
        <label>Additional constraint<input name="constraint" maxLength={240} /></label>
        <div className="review-actions">
          <button className="button button-primary" disabled={busy}>Submit for review</button>
          <button type="button" className="button button-secondary" disabled={busy} onClick={() => send("retire")}>Propose retirement</button>
        </div>
      </form>}
      {versions.filter(({ snapshot }) => snapshot.status !== "retired" && snapshot.version !== active.version)
        .filter((v, i, all) => all.findIndex((other) => other.snapshot.version === v.snapshot.version) === i)
        .map(({ revision, snapshot }) => <button className="button button-secondary" disabled={busy}
          key={revision} onClick={() => send("rollback", { target: revision })}>Propose rollback to {snapshot.version}</button>)}
    </>}
    <h3>Version history</h3>
    {[...history].reverse().map((h) => <details key={h.revision}>
      <summary>#{h.revision} · {h.action} · {h.state} · {h.actor}</summary>
      <small>{new Date(h.at * 1000).toLocaleString()}</small>
      <Diff diff={h.diff} />
    </details>)}
    <p>Repository baseline · {baseline.version}</p>
  </>;
}

export default function Workflows({ request, actor, reload, refresh }) {
  const [workspace, setWorkspace] = useState(null);
  const [choice, setChoice] = useState({ skill: "complaint_escalation", step: "" });
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const path = root + "/" + choice.skill;
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    Promise.all([request(root, { signal }), request(path, { signal })])
      .then(([overview, release]) => {
        if (!signal.aborted) { setWorkspace(overview); setData(release); }
      }).catch((err) => { if (!signal.aborted) setError(err.message); });
    return () => controller.abort();
  }, [request, path, refresh]);

  function select(next) {
    if (next.skill !== choice.skill) setData(null);
    setChoice(next);
    setError("");
  }

  async function save(body, simulation, review = false) {
    setBusy(true);
    setError("");
    try {
      if (review) {
        await request(root + "/onboarding/review", post(body));
        setWorkspace(await request(root));
      } else if (simulation) {
        setResult(null);
        setResult(await request(root + "/simulate", post(body)));
        setWorkspace(await request(root));
      } else {
        await request(path, post(body));
        if (body.action === "publish") reload();
        else setData(await request(path));
      }
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  return <>
    {error && <p role="alert" className="error-banner">{error}</p>}
    {workspace && <div className="workflows">
      <div>
        <Exercise actor={actor} decide={(body) => save(body, false, true)} policy={workspace.onboarding_policy} run={(body) => save(body, true)} result={result} busy={busy} />
        <section className="panel"><h2>Recent simulations</h2>
          {!workspace.recent.length && <p>No simulations yet.</p>}
          {workspace.recent.map((r) => <details key={r.reference}>
            <summary>{r.ticket_id || (r.percent ? r.percent + "%" : r.start_date)} · {label(r.state)}</summary>
            {r.policy} · {r.reviewer} · {new Date(r.at * 1000).toLocaleString()}
            <p>{r.tasks?.join(" / ") || (r.severity || "Discount") + " · " + r.proposed_route + " / Required — " + r.required_route}</p>
          </details>)}
        </section>
      </div>
      <div>
        <section className="panel"><span className="eyebrow">Support evidence</span><h2>Suggested changes</h2>
          {workspace.suggestions.map((s) => <div key={s.ticket}>
            <p>{s.ticket} · {s.evidence}</p>
            <button className="button button-secondary" disabled={busy} onClick={() => select(s)}>{s.step}</button>
          </div>)}
        </section>
        <section className="panel"><h2>Skill maintenance</h2>
          <label>Procedure<select disabled={busy} value={choice.skill} onChange={(e) => select({ skill: e.target.value, step: "" })}>
            {workspace.skills.map((s) => <option key={s} value={s}>{label(s)}</option>)}
          </select></label>
          {data && <Release key={choice.skill + choice.step + data.revision} data={data} actor={actor}
            draft={choice.step} busy={busy} submit={(body) => save(body, false)} />}
        </section>
      </div>
    </div>}
  </>;
}
