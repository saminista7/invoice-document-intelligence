"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api, API_URL, DocumentDetail, Invoice, money } from "@/lib/api";

const FIELDS: { key: keyof Invoice; label: string; type?: string }[] = [
  { key: "invoice_number", label: "Invoice number" },
  { key: "invoice_date", label: "Invoice date", type: "date" },
  { key: "supplier_name", label: "Supplier" },
  { key: "customer_name", label: "Customer" },
  { key: "subtotal", label: "Subtotal", type: "number" },
  { key: "tax", label: "Tax", type: "number" },
  { key: "total", label: "Total", type: "number" },
  { key: "currency", label: "Currency" },
];

export default function DocumentPage() {
  const { id } = useParams<{ id: string }>();
  const [doc, setDoc] = useState<DocumentDetail | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setDoc(await api<DocumentDetail>(`/api/documents/${id}`));
    } catch (e) {
      setError((e as Error).message);
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!doc || (doc.status !== "queued" && doc.status !== "processing")) return;
    const t = setInterval(load, 1500);
    return () => clearInterval(t);
  }, [doc, load]);

  if (error) return <div className="error-box">{error}</div>;
  if (!doc) return <p className="muted">Loading...</p>;

  return (
    <>
      <p><Link href="/">← All documents</Link></p>
      <div className="row">
        <h1 style={{ margin: 0 }}>{doc.filename}</h1>
        <span className={`badge ${doc.status}`}>{doc.status.replace("_", " ")}</span>
        <a className="button right" href={`${API_URL}/api/documents/${doc.id}/file`} target="_blank">Open original</a>
        <button
          disabled={doc.status === "queued" || doc.status === "processing"}
          onClick={async () => {
            await api(`/api/documents/${doc.id}/reprocess`, { method: "POST" });
            load();
          }}
        >
          Reprocess
        </button>
      </div>
      <p className="muted">
        {doc.file_type} · {doc.page_count} page(s){doc.ocr_pages ? `, ${doc.ocr_pages} read with OCR` : ""}
        {doc.processing_ms !== null && ` · processed in ${(doc.processing_ms / 1000).toFixed(1)}s`} · attempt {doc.attempts}
      </p>
      {doc.error && <div className="error-box">{doc.error}</div>}

      {doc.invoices.map((inv) => (
        <InvoiceEditor key={inv.id} invoice={inv} onSaved={load} />
      ))}
      {doc.status !== "failed" && !doc.invoices.length && doc.status !== "processing" && (
        <div className="panel muted">No invoices were found in this document. Its text is still searchable.</div>
      )}

      <h2>Processing history</h2>
      <table>
        <tbody>
          {doc.events.map((e, i) => (
            <tr key={i}>
              <td className="muted small" style={{ width: 170 }}>{new Date(e.created_at).toLocaleString()}</td>
              <td style={{ width: 100 }}><b>{e.stage}</b></td>
              <td>{e.message}</td>
              <td className="num muted small">{e.duration_ms !== null ? `${e.duration_ms} ms` : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>

      {doc.text && (
        <details style={{ marginTop: 16 }}>
          <summary>Extracted text</summary>
          <pre className="text">{doc.text}</pre>
        </details>
      )}
    </>
  );
}

function InvoiceEditor({ invoice, onSaved }: { invoice: Invoice; onSaved: () => void }) {
  const [values, setValues] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const flagged = new Set(invoice.issues.map((i) => i.field));

  useEffect(() => {
    setValues(Object.fromEntries(FIELDS.map((f) => [f.key, invoice[f.key] === null ? "" : String(invoice[f.key])])));
  }, [invoice]);

  async function save() {
    const changes: Record<string, string | number | null> = {};
    for (const f of FIELDS) {
      const original = invoice[f.key] === null ? "" : String(invoice[f.key]);
      if (values[f.key] === original) continue;
      const v = values[f.key].trim();
      if (v === "") {
        changes[f.key] = null;
      } else if (f.type === "number") {
        // People type "1,025.01"; Number() would turn that into NaN and save an empty value.
        const n = Number(v.replace(/[,\s]/g, ""));
        if (!Number.isFinite(n)) {
          setError(`${f.label} must be a number`);
          return;
        }
        changes[f.key] = n;
      } else {
        changes[f.key] = v;
      }
    }
    if (!Object.keys(changes).length) return;
    setSaving(true);
    setError("");
    try {
      await api(`/api/invoices/${invoice.id}`, { method: "PATCH", body: JSON.stringify(changes) });
      onSaved();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="panel">
      <div className="row" style={{ marginBottom: 12 }}>
        <b>Invoice {invoice.invoice_number ?? "(no number)"}</b>
        <span className="muted small">{invoice.source_ref} · read by {invoice.method}</span>
        {invoice.corrected && <span className="badge done">corrected</span>}
        <span className={`badge ${invoice.needs_review ? "needs_review" : "done"} right`}>
          {invoice.needs_review ? "needs review" : "looks good"}
        </span>
      </div>

      {invoice.issues.length > 0 && (
        <ul className="issues" style={{ marginBottom: 12 }}>
          {invoice.issues.map((i, n) => (
            <li key={n} className={i.severity}>{i.message}</li>
          ))}
        </ul>
      )}

      <div className="fields">
        {FIELDS.map((f) => {
          const conf = invoice.confidence[f.key];
          return (
            <div key={f.key} className={`field ${flagged.has(f.key) ? "flagged" : ""}`}>
              <label>
                {f.label}
                {typeof conf === "number" && <span className="conf">{Math.round(conf * 100)}%</span>}
              </label>
              <input
                type={f.type === "date" ? "date" : "text"}
                inputMode={f.type === "number" ? "decimal" : undefined}
                value={values[f.key] ?? ""}
                onChange={(e) => setValues({ ...values, [f.key]: e.target.value })}
              />
            </div>
          );
        })}
      </div>
      <div className="row" style={{ marginTop: 12 }}>
        <button className="primary" onClick={save} disabled={saving}>{saving ? "Saving..." : "Save corrections"}</button>
        {error && <span style={{ color: "var(--bad)" }}>{error}</span>}
      </div>

      {invoice.line_items.length > 0 && (
        <>
          <h2>Line items</h2>
          <table>
            <thead>
              <tr><th>Description</th><th className="num">Qty</th><th className="num">Unit price</th><th className="num">Amount</th></tr>
            </thead>
            <tbody>
              {invoice.line_items.map((li, n) => (
                <tr key={n}>
                  <td>{li.description}</td>
                  <td className="num">{li.quantity ?? "—"}</td>
                  <td className="num">{money(li.unit_price)}</td>
                  <td className="num">{money(li.amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}

      {invoice.corrections && invoice.corrections.length > 0 && (
        <p className="muted small">
          Edited: {invoice.corrections.map((c) => `${c.field} (${c.old_value ?? "empty"} → ${c.new_value ?? "empty"})`).join(", ")}
        </p>
      )}
    </div>
  );
}
