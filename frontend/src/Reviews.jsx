import { useEffect, useState } from "react";
import { Brain, RefreshCw } from "lucide-react";
import Sandbox from "./Sandbox";
import "./Reviews.css";

export function SignIn({ signIn }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const key = form.elements.key.value.trim();
    form.reset();
    setBusy(true);
    try {
      await signIn(key);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }
  return <main className="signin">
    <form className="panel planner-form" onSubmit={submit}>
      <span className="brand-mark"><Brain size={24} /></span>
      <h1>Company Brain</h1>
      <p>Sign in with your personal workspace key.</p>
      <label htmlFor="key" className="field-label">Access key</label>
      <input id="key" name="key" type="password" autoComplete="off" required />
      {error && <p role="alert">{error}</p>}
      <button className="button button-primary full-width" disabled={busy}>Sign in</button>
      <p className="field-hint">Your key stays in memory until sign-out or reload.</p>
    </form>
  </main>;
}

const label = (state) => state.replaceAll("_", " ");
const time = (stamp) => new Date(stamp * 1000).toLocaleString();

function ReviewDetail({ item, actor, decide, simulate, busy }) {
  const plan = item.snapshot;
  const pending = item.state === "pending_approval";
  const [choice, setChoice] = useState("");
  return <article className="panel review-detail">
    <span className="eyebrow">{item.demo ? "Demo / " : ""}Version {item.plan_version} / {label(item.state)}</span>
    <h2>{label(item.skill_id)}</h2>
    <p>Created by {item.owner} on {time(item.created_at)}</p>
    {plan.mode === "policy" && <>
      <dl>
        <dt>Customer</dt><dd>{plan.customer_id}</dd>
        <dt>Order</dt><dd>{plan.order_id}</dd>
        <dt>Requested</dt><dd>INR {plan.requested_amount}</dd>
        <dt>Order total</dt><dd>{plan.recorded_amount ? "INR " + plan.recorded_amount : "Unavailable"}</dd>
        <dt>Evaluation date</dt><dd>{plan.as_of_date}</dd>
        <dt>Reason</dt><dd>{plan.refund_reason}</dd>
        <dt>Policy</dt><dd>{plan.policy ? plan.policy.id + " v" + plan.policy.version : "Unavailable"}</dd>
        <dt>Skill version</dt><dd>{plan.skill_version || "Unavailable"}</dd>
      </dl>
      <p>{plan.reason}</p>
      <p>{plan.evidence.join(" / ")}</p>
    </>}
    {item.expires_at && (pending || item.state === "approved") && <p>Expires {time(item.expires_at)}</p>}
    <details><summary>Plan steps</summary>
      <ol>{item.steps.map((step) => <li key={step.order}>{label(step.name)} / {label(step.status || "preview")}</li>)}</ol>
    </details>
    <h3>Audit history</h3>
    <ol className="review-history">{item.history.map((event) =>
      <li key={event.state}><strong>{label(event.state)}</strong> / {event.actor} ({event.role})
        <small>{time(event.at)}</small></li>)}</ol>
    <p>Review decisions never trigger payments.</p>
    {pending && actor.name === item.owner && <p>A different manager must decide this request.</p>}
    {pending && actor.role === "manager" && actor.name !== item.owner &&
      <div className="review-actions">
        {choice ? <>
          <button className="button button-primary" disabled={busy} onClick={() => decide(choice)}>Confirm {choice}</button>
          <button className="button button-secondary" disabled={busy} onClick={() => setChoice("")}>Cancel</button>
        </> : ["approve", "reject", "expire"].map((action) =>
          <button key={action} className={`button button-${action === "approve" ? "primary" : "secondary"}`}
            disabled={busy} onClick={() => setChoice(action)}>{action[0].toUpperCase() + action.slice(1)}</button>)}
      </div>}
    {item.run && <Sandbox item={item} actor={actor} busy={busy} simulate={simulate} />}
  </article>;
}

export function Reviews({ actor, request }) {
  const [pending, setPending] = useState(actor.role === "manager");
  const [cursor, setCursor] = useState(null);
  const [refresh, setRefresh] = useState(0);
  const [data, setData] = useState(null);
  const [item, setItem] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({ pending });
    if (cursor) params.set("before", cursor);
    request("/api/plans?" + params, { signal: controller.signal })
      .then((result) => { if (!controller.signal.aborted) setData(result); })
      .catch((err) => { if (!controller.signal.aborted) setError(err.message); });
    return () => controller.abort();
  }, [cursor, pending, refresh, request]);

  function load(next, filter = pending) {
    setItem(null);
    setData(null);
    setError("");
    setCursor(next);
    setPending(filter);
    setRefresh((n) => n + 1);
  }

  async function open(id, action) {
    setBusy(true);
    setError("");
    try {
      const result = await request("/api/plans/" + id + (action ? "/decision" : ""),
        action ? { method: "POST", body: JSON.stringify({ action }) } : {});
      if (result.snapshot.mode === "policy") {
        result.run = await request("/api/plans/" + id + "/sandbox");
      }
      setItem(result);
    } catch (err) {
      setItem(null);
      setError(err.message);
    } finally {
      setBusy(false);
      setRefresh((n) => n + 1);
    }
  }

  async function simulate(command) {
    setBusy(true);
    try {
      await request("/api/plans/" + item.plan_id + "/sandbox",
        { method: "POST", body: JSON.stringify(command) });
    } catch (err) {
      await open(item.plan_id);
      setError(err.message);
      return;
    }
    await open(item.plan_id);
  }

  return <>
    <div className="review-actions">
      <button disabled={busy} className="button button-secondary" aria-pressed={pending} onClick={() => load(null, true)}>Pending</button>
      <button disabled={busy} className="button button-secondary" aria-pressed={!pending} onClick={() => load(null, false)}>All plans</button>
      <button disabled={busy} className="button button-secondary" onClick={() => load(null)}><RefreshCw size={14} />Refresh list</button>
    </div>
    {error && <p role="alert" className="error-banner">{error}</p>}
    <div className="review-grid">
      <div className="panel review-list">
        {!data && !error && <p>Loading plans...</p>}
        {data?.plans.length === 0 && <p>{pending ? "No pending requests on this page." : "No saved plans yet."}</p>}
        {data?.plans.map((row) =>
          <button key={row.plan_id} disabled={busy} aria-pressed={row.plan_id === item?.plan_id}
            onClick={() => open(row.plan_id)}>
            <strong>{row.demo ? "Demo / " : ""}{row.order_id || label(row.skill_id)} / v{row.plan_version}</strong>
            <span>{label(row.state)}</span><small>{row.owner} / {time(row.created_at)}</small>
          </button>)}
        {data?.next && <button disabled={busy} onClick={() => load(data.next)}>Older plans</button>}
      </div>
      {item ? <ReviewDetail key={item.plan_id} item={item} actor={actor} busy={busy}
        simulate={simulate} decide={(action) => open(item.plan_id, action)} /> :
        <div className="panel review-detail">Select a plan to inspect its evidence and history.</div>}
    </div>
  </>;
}
