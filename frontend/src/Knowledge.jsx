import { useEffect, useState } from "react";
import { ArrowRight, BookOpen, FileText, Network, Search } from "lucide-react";
import "./Knowledge.css";

const base = "/api/knowledge";

function Source({ document, chunkId, request }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    request(`${base}/documents/${document.id}`, { signal: controller.signal })
      .then(setData)
      .catch((err) => { if (!controller.signal.aborted) setError(err.message); });
    return () => controller.abort();
  }, [document.id, request]);

  return (
    <article className="panel kb-source">
      <span className="eyebrow"><BookOpen size={14} /> Source preview</span>
      <h2>{document.title}</h2>
      <p>{document.source_id} &middot; v{document.version} &middot; Revision {document.revision}</p>
      <small>{document.source}</small>
      {error && <p role="alert">{error}</p>}
      {!data && !error && <p role="status">Loading source...</p>}
      {data?.chunks.map((chunk) => (
        <section key={chunk.id} className={chunk.id === chunkId ? "kb-match" : ""}>
          <small>Chunk {chunk.id}</small>
          <div className="kb-copy">{chunk.content.split("\n").map((line, i) =>
            line.startsWith("#") ? <h3 key={i}>{line.replace(/^#+\s*/, "")}</h3>
              : <span key={i}>{line}{"\n"}</span>
          )}</div>
        </section>
      ))}
    </article>
  );
}

export default function Knowledge({ request }) {
  const [docs, setDocs] = useState([]);
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState("keyword");
  const [results, setResults] = useState(null);
  const [selected, setSelected] = useState(null);
  const [order, setOrder] = useState("ORD-18291");
  const [links, setLinks] = useState(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const graph = mode === "order";

  useEffect(() => {
    const controller = new AbortController();
    request(`${base}/documents`, { signal: controller.signal })
      .then(({ documents }) => {
        setDocs(documents);
        setSelected(documents[0]);
      })
      .catch((err) => { if (!controller.signal.aborted) setError(err.message); })
      .finally(() => { if (!controller.signal.aborted) setBusy(false); });
    return () => controller.abort();
  }, [request]);

  function reset(nextMode) {
    setMode(nextMode);
    setResults(null);
    setLinks(null);
    setSelected(nextMode === "order" ? null : docs[0]);
    setQuery("");
    setError("");
  }

  async function submit(event) {
    event.preventDefault();
    if (!graph && !query.trim()) return reset(mode);
    setBusy(true);
    setError("");
    setSelected(null);
    setResults(null);
    setLinks(null);
    try {
      if (graph) {
        const data = await request(`${base}/orders/${encodeURIComponent(order.trim().toUpperCase())}`);
        setLinks(data);
        setSelected(docs.find((doc) => doc.source_id === data.policy_id && doc.version === data.policy_version));
      } else {
        const data = await request(`${base}/search`, {
          method: "POST", body: JSON.stringify({ query: query.trim(), mode }),
        });
        setResults(data.results);
        setSelected(data.results[0]);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="kb">
      <form onSubmit={submit} className="panel kb-search">
        <select aria-label="Search mode" value={mode} disabled={busy} onChange={(e) => reset(e.target.value)}>
          <option value="keyword">Keyword</option>
          <option value="semantic">Semantic</option>
          <option value="order">Order relationships</option>
        </select>
        <input aria-label={graph ? "Order ID" : "Search documents"} disabled={busy}
          value={graph ? order : query} maxLength={graph ? 16 : 500}
          placeholder={graph ? "ORD-18291" : "Try refund approval or discount policy"}
          onChange={(e) => graph ? setOrder(e.target.value) : setQuery(e.target.value)} />
        <button className="button button-primary" disabled={busy || (graph && !order.trim())}>
          {graph ? <Network size={16} /> : <Search size={16} />}
          {graph ? "Explore" : "Search"}
        </button>
      </form>
      {mode === "semantic" && <p>Semantic search sends your query to Gemini. Use approved information only.</p>}
      {busy && <p role="status">Loading knowledge...</p>}
      {error && <p role="alert" className="error-banner">{error}</p>}
      <div className="kb-grid">
        <div className="panel kb-list">
          {graph ? <>
            <span className="eyebrow">Order relationships</span>
            {!links ? <p>Enter an order ID to find the customer, policy and procedure.</p> : <>
              <p>Customer <strong>{links.customer_id}</strong> placed order <strong>{links.order_id}</strong>.</p>
              {["policy", "procedure"].map((type) => {
                const id = links[`${type}_id`];
                const doc = docs.find((item) => item.source_id === id &&
                  (type !== "policy" || item.version === links.policy_version));
                return <button key={type} disabled={!doc} aria-pressed={!!doc && selected?.id === doc.id}
                  onClick={() => setSelected(doc)}>
                  <Network size={16} /><span>{type === "policy" ? "Governed by" : "Follow procedure"}
                    <small>{id} {doc ? `v${doc.version}` : "(source unavailable)"}</small></span><ArrowRight size={14} />
                </button>;
              })}
            </>}
          </> : <>
            <div className="kb-heading"><span className="eyebrow">{results ? "Matches" : "Published sources"} ({(results ?? docs).length})</span>
              {results && <button onClick={() => reset(mode)}>Clear</button>}</div>
            {!busy && !error && !(results ?? docs).length &&
              <p>{results ? "No matches. Try another search or check the index." : "No published documents. Run ingestion first."}</p>}
            {(results ?? docs).map((doc) =>
              <button key={doc.chunk_id ?? doc.id} disabled={busy} onClick={() => setSelected(doc)}
                aria-pressed={selected?.id === doc.id && selected?.chunk_id === doc.chunk_id}>
                <FileText size={16} /><span>{doc.title}
                  <small>{doc.source_id} &middot; v{doc.version}</small>
                  {doc.chunk_id && <small>Chunk {doc.chunk_id}{doc.distance != null && ` / Distance ${doc.distance.toFixed(3)}`}</small>}
                </span><ArrowRight size={14} />
              </button>
            )}
          </>}
        </div>
        {selected ? <Source key={selected.id} document={selected} chunkId={selected.chunk_id} request={request} />
          : <div className="panel kb-placeholder"><BookOpen size={26} />Select a source to preview its contents.</div>}
      </div>
    </div>
  );
}
