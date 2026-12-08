export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const API_KEY = process.env.NEXT_PUBLIC_API_KEY ?? "";

export type Issue = { code: string; field: string | null; severity: "error" | "warning"; message: string };
export type LineItem = { description: string; quantity: number | null; unit_price: number | null; amount: number | null };
export type Invoice = {
  id: number;
  document_id: number;
  source_ref: string;
  method: string;
  invoice_number: string | null;
  invoice_date: string | null;
  supplier_name: string | null;
  customer_name: string | null;
  subtotal: number | null;
  tax: number | null;
  total: number | null;
  currency: string | null;
  line_items: LineItem[];
  confidence: Record<string, number | string[]>;
  needs_review: boolean;
  corrected: boolean;
  issues: Issue[];
  corrections?: { field: string; old_value: string | null; new_value: string | null; created_at: string }[];
};
export type DocumentRow = {
  id: number;
  filename: string;
  file_type: string;
  size_bytes: number;
  status: "queued" | "processing" | "done" | "needs_review" | "failed";
  error: string | null;
  attempts: number;
  page_count: number;
  pages_done: number;
  ocr_pages: number;
  processing_ms: number | null;
  invoice_count: number;
  review_count: number;
  created_at: string;
};
export type DocumentDetail = DocumentRow & {
  invoices: Invoice[];
  events: { stage: string; message: string; duration_ms: number | null; created_at: string }[];
  text: string | null;
};

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (API_KEY) headers.set("X-API-Key", API_KEY);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const res = await fetch(`${API_URL}${path}`, { ...init, headers, cache: "no-store" });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {}
    throw new Error(detail);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

export function money(v: number | null | undefined, currency?: string | null) {
  if (v === null || v === undefined) return "—";
  return `${currency ? currency + " " : ""}${v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function fileSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}
