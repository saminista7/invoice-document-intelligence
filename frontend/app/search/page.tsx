"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";
import { api, money } from "@/lib/api";

type Result = {
  score: number;
  document_id: number;
  filename: string;
  invoice_id: number | null;
  invoice_number: string | null;
  supplier_name: string | null;
  total: number | null;
  currency: string | null;
  snippet: string;
};

export default function SearchPage() {
  const [q, setQ] = useState("");
  const [results, setResults] = useState<Result[] | null>(null);
  const [error, setError] = useState("");

  async function search(e: FormEvent) {
    e.preventDefault();
    if (q.trim().length < 2) return;
    try {
      const r = await api<{ results: Result[] }>(`/api/search?q=${encodeURIComponent(q)}`);
      setResults(r.results);
      setError("");
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <>
      <h1>Search</h1>
      <p className="muted">Search by meaning, not only exact words. For example: &quot;office furniture&quot;, &quot;catering for a hospital&quot;.</p>
      <form className="row panel" onSubmit={search}>
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="What are you looking for?" style={{ flex: 1 }} />
        <button className="primary" type="submit">Search</button>
      </form>
      {error && <div className="error-box">{error}</div>}
      {results && !results.length && <p className="muted">Nothing found.</p>}
      {results?.map((r, i) => (
        <div className="panel" key={i}>
          <div className="row">
            <Link href={`/documents/${r.document_id}`}><b>{r.invoice_number ?? r.filename}</b></Link>
            <span className="muted">{r.supplier_name}</span>
            <span className="right">{money(r.total, r.currency)}</span>
            <span className="muted small">match {(r.score * 100).toFixed(0)}%</span>
          </div>
          <div className="muted small" style={{ marginTop: 6 }}>{r.filename} · {r.snippet}</div>
        </div>
      ))}
    </>
  );
}
