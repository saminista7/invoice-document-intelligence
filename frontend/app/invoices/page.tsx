"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { api, money } from "@/lib/api";

type Row = {
  id: number;
  document_id: number;
  filename: string;
  source_ref: string;
  invoice_number: string | null;
  invoice_date: string | null;
  supplier_name: string | null;
  customer_name: string | null;
  total: number | null;
  currency: string | null;
  needs_review: boolean;
};

const EMPTY = { q: "", supplier: "", date_from: "", date_to: "", min_total: "", max_total: "", needs_review: "" };

export default function InvoicesPage() {
  const [filters, setFilters] = useState(EMPTY);
  const [rows, setRows] = useState<Row[]>([]);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState("");

  const load = useCallback(async (f = EMPTY) => {
    const params = new URLSearchParams(Object.entries(f).filter(([, v]) => v !== ""));
    params.set("limit", "200");
    try {
      const page = await api<{ total: number; items: Row[] }>(`/api/invoices?${params}`);
      setRows(page.items);
      setTotal(page.total);
      setError("");
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  function submit(e: FormEvent) {
    e.preventDefault();
    load(filters);
  }

  const set = (k: keyof typeof EMPTY) => (e: { target: { value: string } }) => setFilters({ ...filters, [k]: e.target.value });

  return (
    <>
      <h1>Invoices</h1>
      <form className="panel row" onSubmit={submit}>
        <input placeholder="Keyword, number or text" value={filters.q} onChange={set("q")} style={{ width: 220 }} />
        <input placeholder="Supplier" value={filters.supplier} onChange={set("supplier")} />
        <label className="muted small">From <input type="date" value={filters.date_from} onChange={set("date_from")} /></label>
        <label className="muted small">To <input type="date" value={filters.date_to} onChange={set("date_to")} /></label>
        <input placeholder="Min total" inputMode="decimal" value={filters.min_total} onChange={set("min_total")} style={{ width: 100 }} />
        <input placeholder="Max total" inputMode="decimal" value={filters.max_total} onChange={set("max_total")} style={{ width: 100 }} />
        <select value={filters.needs_review} onChange={set("needs_review")}>
          <option value="">Any review state</option>
          <option value="true">Needs review</option>
          <option value="false">Looks good</option>
        </select>
        <button className="primary" type="submit">Filter</button>
        <button type="button" onClick={() => { setFilters(EMPTY); load(); }}>Clear</button>
      </form>

      {error && <div className="error-box">{error}</div>}
      <p className="muted">{total} invoice(s)</p>
      <table>
        <thead>
          <tr>
            <th>Invoice</th><th>Date</th><th>Supplier</th><th>Customer</th><th className="num">Total</th><th>Source</th><th></th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td><Link href={`/documents/${r.document_id}`}>{r.invoice_number ?? "(no number)"}</Link></td>
              <td>{r.invoice_date ?? "—"}</td>
              <td>{r.supplier_name ?? "—"}</td>
              <td>{r.customer_name ?? "—"}</td>
              <td className="num">{money(r.total, r.currency)}</td>
              <td className="muted small">{r.filename}<br />{r.source_ref}</td>
              <td>{r.needs_review && <span className="badge needs_review">review</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
