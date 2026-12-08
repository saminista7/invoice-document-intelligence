"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type Item = {
  invoice_number: string;
  status: "match" | "mismatch";
  sources: { document_id: number; filename: string; file_type: string; source_ref: string }[];
  differences: { field: string; values: { value: string | number; documents: number[] }[] }[];
};

export default function CrossCheckPage() {
  const [data, setData] = useState<{ checked: number; mismatches: number; items: Item[] } | null>(null);
  const [onlyMismatches, setOnlyMismatches] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    api<{ checked: number; mismatches: number; items: Item[] }>("/api/cross-check")
      .then(setData)
      .catch((e) => setError(e.message));
  }, []);

  if (error) return <div className="error-box">{error}</div>;
  if (!data) return <p className="muted">Loading...</p>;
  const items = onlyMismatches ? data.items.filter((i) => i.status === "mismatch") : data.items;

  return (
    <>
      <h1>Cross-check</h1>
      <p className="muted">
        Invoices that appear in more than one document (PDF against PDF, or PDF against an Excel/CSV ledger) are compared
        field by field. {data.checked} invoice number(s) checked, {data.mismatches} disagree.
      </p>
      <label className="row" style={{ marginBottom: 12 }}>
        <input type="checkbox" checked={onlyMismatches} onChange={(e) => setOnlyMismatches(e.target.checked)} />
        Show only mismatches
      </label>
      {items.map((item) => (
        <div className="panel" key={item.invoice_number}>
          <div className="row">
            <b>{item.invoice_number}</b>
            <span className={`badge ${item.status === "match" ? "done" : "failed"}`}>{item.status}</span>
          </div>
          <p className="small muted">
            Found in:{" "}
            {item.sources.map((s, i) => (
              <span key={i}>
                {i > 0 && ", "}
                <Link href={`/documents/${s.document_id}`}>{s.filename}</Link> ({s.source_ref})
              </span>
            ))}
          </p>
          {item.differences.map((d) => (
            <div key={d.field} className="small">
              <b>{d.field}</b>:{" "}
              {d.values.map((v, i) => (
                <span key={i}>{i > 0 && " vs "}{String(v.value)} (doc {v.documents.join(", ")})</span>
              ))}
            </div>
          ))}
        </div>
      ))}
      {!items.length && <p className="muted">Nothing to show.</p>}
    </>
  );
}
