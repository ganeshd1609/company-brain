const samples = {
  laptop: ["Laptop", "CUST-1001", "ORD-18291", "75000"],
  camera: ["Camera", "CUST-1002", "ORD-18292", "42000"],
  tablet: ["Tablet", "CUST-1005", "ORD-18295", "36000"],
};

const money = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });

export function RefundOptions({ preview, scenario, onMode, onSample }) {
  function selectExample(event) {
    const key = event.target.value;
    if (!key) return onSample("", {});
    const [, customer_id, order_id, refund_amount] = samples[key];
    onSample(key, { customer_id, order_id, refund_amount, refund_reason: "Product defect" });
  }
  return <>
    <label className="field-label" htmlFor="review-mode">Review mode</label>
    <select id="review-mode" value={preview ? "preview" : "policy"}
      onChange={(e) => onMode(e.target.value === "preview")}>
      <option value="policy">Check records and policy</option>
      <option value="preview">Generic preview only</option>
    </select>
    {!preview && <>
      <label className="field-label" htmlFor="sample-order">Evaluation date and sample</label>
      <select id="sample-order" value={scenario} onChange={selectExample}>
        <option value="">Today / Enter order details</option>
        {Object.entries(samples).map(([key, [product, , id, amount]]) =>
          <option key={key} value={key}>Demo / {product} / {id} / {money.format(amount)}</option>)}
      </select>
      {scenario && <p className="field-hint">Demo date locked to 20 September 2026, including edits.</p>}
    </>}
    <div className="form-divider" />
  </>;
}

export function RefundDecision({ plan }) {
  return (
    <section className="plan-status-block refund-decision" aria-live="polite">
      <span className="eyebrow">{plan.demo ? "Demo policy check" : "Policy check"} / {plan.as_of_date}</span>
      <span className={`plan-status status-${plan.status}`}>{plan.status.replaceAll("_", " ")}</span>
      <p>{plan.reason}</p>
      <dl>
        <dt>Order</dt><dd>{plan.order_id}</dd>
        <dt>Requested</dt><dd>{money.format(plan.requested_amount)}</dd>
        {plan.recorded_amount != null && <><dt>Order total</dt><dd>{money.format(plan.recorded_amount)}</dd></>}
        <dt>Eligible</dt><dd>{plan.eligible == null ? "Undetermined" : plan.eligible ? "Yes" : "No"}</dd>
        <dt>Manager approval</dt><dd>{plan.approval_required == null ? "Not evaluated" :
          plan.required_role || (plan.eligible ? "Not required" : "Not applicable")}</dd>
        <dt>Stopped at</dt><dd>{plan.stop_at.replaceAll("_", " ")}</dd>
        {plan.policy && <><dt>Policy</dt><dd>{plan.policy.id} v{plan.policy.version}</dd></>}
      </dl>
      {plan.evidence.length > 0 && <details><summary>Evidence sources</summary>
        {plan.evidence.map((source) => <p key={source}>{source}</p>)}</details>}
      <p>{plan.status === "pending_approval" ? "Queued for another manager to review. " : ""}No payment was sent.</p>
    </section>
  );
}
