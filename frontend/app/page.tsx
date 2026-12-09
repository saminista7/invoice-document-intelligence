"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, DocumentRow, fileSize } from "@/lib/api";

type Stats = { documents: number; invoices: number; needs_review: number; by_status: Record<string, number> };

export default function DocumentsPage() {
  const [docs, setDocs] = useState<DocumentRow[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [status, setStatus] = useState("");
  const [uploading, setUploading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState("");
  const [canReset, setCanReset] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    try {
      const qs = status ? `?status=${status}&limit=100` : "?limit=100";
      const [page, s] = await Promise.all([
        api<{ items: DocumentRow[] }>(`/api/documents${qs}`),
        api<Stats>("/api/stats"),
      ]);
      setDocs(page.items);
      setStats(s);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [status]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    api<{ reset?: boolean }>("/api/health")
      .then((h) => setCanReset(!!h.reset))
      .catch(() => setCanReset(false));
  }, []);

  async function resetAll() {
    if (!confirm("Delete every document and result?")) return;
    try {
      await api("/api/reset", { method: "POST" });
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  // Keep polling while anything is still in progress.
  const busy = docs.some((d) => d.status === "queued" || d.status === "processing");
  useEffect(() => {
    if (!busy) return;
    const t = setInterval(load, 1500);
    return () => clearInterval(t);
  }, [busy, load]);

  async function upload(files: FileList | File[]) {
    if (!files.length) return;
    const form = new FormData();
    Array.from(files).forEach((f) => form.append("files", f));
    setUploading(true);
    setError("");
    try {
      await api("/api/documents", { method: "POST", body: form });
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setUploading(false);
      if (input.current) input.current.value = "";
    }
  }

  async function reprocess(id: number) {
    try {
      await api(`/api/documents/${id}/reprocess`, { method: "POST" });
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h1>Documents</h1>
        {canReset && (
          <button type="button" onClick={resetAll}>
            Reset demo
          </button>
        )}
      </div>
      {stats && (
        <div className="stats">
          <div className="stat"><b>{stats.documents}</b><span className="muted">documents</span></div>
          <div className="stat"><b>{stats.invoices}</b><span className="muted">invoices extracted</span></div>
          <div className="stat"><b>{stats.needs_review}</b><span className="muted">invoices need review</span></div>
          <div className="stat"><b>{stats.by_status.failed ?? 0}</b><span className="muted">failed documents</span></div>
        </div>
      )}

      <div
        className={`dropzone ${dragging ? "active" : ""}`}
        onClick={() => input.current?.click()}
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => { e.preventDefault(); setDragging(false); upload(e.dataTransfer.files); }}
      >
        <input
          ref={input}
          type="file"
          multiple
          hidden
          accept=".pdf,.jpg,.jpeg,.png,.tif,.tiff,.xlsx,.xls,.csv"
          onChange={(e) => e.target.files && upload(e.target.files)}
        />
        <b>{uploading ? "Uploading..." : "Drop files here or click to choose"}</b>
        <div className="muted small">PDF, JPG, PNG, TIFF, XLSX, XLS, CSV. Several files at once is fine.</div>
      </div>

      {error && <div className="error-box">{error}</div>}

      <div className="row" style={{ marginBottom: 8 }}>
        <select value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All statuses</option>
          <option value="processing">Processing</option>
          <option value="done">Done</option>
          <option value="needs_review">Needs review</option>
          <option value="failed">Failed</option>
        </select>
        {stats?.by_status.failed ? (
          <button
            onClick={async () => {
              await api("/api/documents/reprocess-failed", { method: "POST" });
              load();
            }}
          >
            Retry all failed
          </button>
        ) : null}
      </div>

      <table>
        <thead>
          <tr>
            <th>File</th>
            <th>Type</th>
            <th>Status</th>
            <th>Progress</th>
            <th className="num">Invoices</th>
            <th className="num">Time</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {docs.map((d) => (
            <tr key={d.id}>
              <td>
                <Link href={`/documents/${d.id}`}>{d.filename}</Link>
                <div className="muted small">{fileSize(d.size_bytes)}</div>
                {d.error && <div className="small" style={{ color: "var(--bad)" }}>{d.error}</div>}
              </td>
              <td>{d.file_type}</td>
              <td><span className={`badge ${d.status}`}>{d.status.replace("_", " ")}</span></td>
              <td>
                {d.status === "processing" && d.page_count > 0 ? (
                  <>
                    <div className="progress"><div style={{ width: `${(100 * d.pages_done) / d.page_count}%` }} /></div>
                    <span className="muted small">page {d.pages_done} of {d.page_count}</span>
                  </>
                ) : d.page_count ? (
                  <span className="muted small">
                    {d.page_count} page{d.page_count > 1 ? "s" : ""}
                    {d.ocr_pages ? `, ${d.ocr_pages} by OCR` : ""}
                  </span>
                ) : null}
              </td>
              <td className="num">
                {d.invoice_count}
                {d.review_count ? <span className="muted small"> ({d.review_count} to review)</span> : null}
              </td>
              <td className="num">{d.processing_ms !== null ? `${(d.processing_ms / 1000).toFixed(1)}s` : ""}</td>
              <td>
                {(d.status === "failed" || d.status === "needs_review" || d.status === "done") && (
                  <button onClick={() => reprocess(d.id)}>Reprocess</button>
                )}
              </td>
            </tr>
          ))}
          {!docs.length && (
            <tr><td colSpan={7} className="muted">No documents yet. Upload some above.</td></tr>
          )}
        </tbody>
      </table>
    </>
  );
}
