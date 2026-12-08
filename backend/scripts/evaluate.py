"""Run the full pipeline over the labelled dataset and measure it.

Uses a fresh SQLite database so it never touches real data. Every file goes through the
same code path as an upload: type detection, text/OCR, extraction, validation, indexing.

    python scripts/evaluate.py --data ../dataset --report ../docs/evaluation.md
"""

import argparse
import json
import os
import shutil
import statistics
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

tmp = Path(tempfile.mkdtemp(prefix="docintel-eval-"))
os.environ["DATABASE_URL"] = f"sqlite:///{tmp / 'eval.db'}"
os.environ.setdefault("EMBEDDING_BACKEND", "hash")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings  # noqa: E402
from app.db import SessionLocal, init_db  # noqa: E402
from app.models import Document  # noqa: E402
from app.pipeline.loaders import CorruptFile, UnsupportedFile, detect_type  # noqa: E402
from app.pipeline.normalize import norm_invoice_number, norm_text  # noqa: E402
from app.pipeline.process import process_document  # noqa: E402
from app.pipeline.validate import cross_check  # noqa: E402

FIELDS = ["invoice_number", "invoice_date", "supplier_name", "customer_name", "subtotal", "tax", "total", "currency"]


def same(field, expected, got) -> bool:
    if expected is None:
        return got is None
    if got is None:
        return False
    if field in ("subtotal", "tax", "total"):
        return abs(float(expected) - float(got)) <= 0.01
    if field == "invoice_number":
        return norm_invoice_number(expected) == norm_invoice_number(got)
    if field in ("supplier_name", "customer_name"):
        return norm_text(expected) == norm_text(got)
    return str(expected) == str(got)


def items_match(expected, got) -> bool:
    if len(expected) != len(got):
        return False
    return all(abs(e["amount"] - (g.get("amount") or 0)) <= 0.01 for e, g in zip(expected, got))


def pct(a, b) -> str:
    return f"{100 * a / b:.1f}%" if b else "n/a"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="../dataset")
    ap.add_argument("--report", default="../docs/evaluation.md")
    ap.add_argument("--json", default="../docs/evaluation.json")
    args = ap.parse_args()

    data = Path(args.data)
    labels = json.loads((data / "labels.json").read_text(encoding="utf-8"))
    settings.upload_dir = tmp / "uploads"
    settings.upload_dir.mkdir(parents=True)
    init_db()

    session = SessionLocal()
    runs = []
    for name, truth in sorted(labels.items()):
        src = data / "files" / name
        dst = settings.upload_dir / name
        shutil.copy(src, dst)
        doc = Document(filename=name, stored_path=str(dst), sha256=_sha(src), size_bytes=src.stat().st_size, file_type="")
        try:
            doc.file_type = detect_type(name, src.read_bytes()[:4096])
        except (CorruptFile, UnsupportedFile) as exc:
            doc.file_type, doc.status, doc.error = "unknown", "failed", str(exc)
        session.add(doc)
        session.commit()

        started = time.perf_counter()
        if doc.status != "failed":
            process_document(doc.id)
        seconds = time.perf_counter() - started
        session.expire_all()
        doc = session.get(Document, doc.id)
        runs.append({"name": name, "truth": truth, "doc": doc, "seconds": seconds})
        print(f"{name:32s} {doc.status:13s} {seconds:6.2f}s  invoices={len(doc.invoices)}")

    # ---------------------------------------------------------------- metrics
    field_hits = defaultdict(int)
    field_total = defaultdict(int)
    hold_hits = defaultdict(int)
    hold_total = defaultdict(int)
    kind_hits = defaultdict(lambda: [0, 0])
    items_ok = items_total = 0
    expected_invoices = found_invoices = 0
    flags_expected = flags_caught = 0
    clean_invoices = clean_flagged = 0
    errors = []
    timing = defaultdict(list)
    pages_total = 0

    ok_docs = failed_docs = expected_fail = caught_fail = 0
    for r in runs:
        truth, doc = r["truth"], r["doc"]
        if truth.get("expect_failure"):
            expected_fail += 1
            caught_fail += doc.status == "failed"
            continue
        if doc.status == "failed":
            failed_docs += 1
            errors.append(f"{r['name']}: {doc.error}")
        else:
            ok_docs += 1
        timing[truth["kind"]].append(r["seconds"])
        pages_total += doc.page_count or 0

        overrides = truth.get("ledger_overrides", {})
        found = {norm_invoice_number(i.invoice_number): i for i in doc.invoices if i.invoice_number}
        leftovers = [i for i in doc.invoices if not i.invoice_number]
        expected_invoices += len(truth["invoices"])
        found_invoices += len(doc.invoices)

        for exp in truth["invoices"]:
            exp = {**exp, **overrides.get(exp["invoice_number"], {})}
            got = found.get(norm_invoice_number(exp["invoice_number"])) or (leftovers.pop(0) if leftovers else None)
            for f in FIELDS:
                hit = got is not None and same(f, exp[f], getattr(got, f))
                if truth.get("holdout"):
                    hold_hits[f] += hit
                    hold_total[f] += 1
                    if not hit and len(errors) < 60:
                        errors.append(f"[held-out] {r['name']} {f}: expected {exp[f]!r}, got {getattr(got, f) if got else None!r}")
                    continue
                field_hits[f] += hit
                field_total[f] += 1
                kind_hits[truth["kind"]][0] += hit
                kind_hits[truth["kind"]][1] += 1
                if not hit and got is not None and len(errors) < 60:
                    errors.append(f"{r['name']} {f}: expected {exp[f]!r}, got {getattr(got, f)!r}")
            if exp["line_items"]:
                items_total += 1
                items_ok += got is not None and items_match(exp["line_items"], got.line_items or [])

            codes = {i.code for i in got.issues} if got else set()
            if truth["expected_flags"]:
                for code in truth["expected_flags"]:
                    flags_expected += 1
                    flags_caught += code in codes and got.needs_review
            elif got is not None:
                clean_invoices += 1
                clean_flagged += got.needs_review

    report = cross_check(session)
    mismatches = [x for x in report if x["status"] == "mismatch"]
    planted = next(iter(labels["ledger_q1.xlsx"]["ledger_overrides"]))
    planted_caught = any(
        norm_invoice_number(x["invoice_number"]) == norm_invoice_number(planted)
        and any(d["field"] == "total" for d in x["differences"])
        for x in mismatches
    )

    all_times = [s for v in timing.values() for s in v]
    n_docs = ok_docs + failed_docs
    result = {
        "documents": n_docs,
        "success_rate": ok_docs / n_docs,
        "failure_rate": failed_docs / n_docs,
        "corrupt_files_rejected": f"{caught_fail}/{expected_fail}",
        "invoice_detection": f"{found_invoices}/{expected_invoices}",
        "field_accuracy": {f: field_hits[f] / field_total[f] for f in FIELDS},
        "overall_field_accuracy": sum(field_hits.values()) / sum(field_total.values()),
        "accuracy_by_kind": {k: v[0] / v[1] for k, v in kind_hits.items()},
        "holdout_field_accuracy": {f: hold_hits[f] / hold_total[f] for f in FIELDS} if hold_total else None,
        "holdout_overall": sum(hold_hits.values()) / sum(hold_total.values()) if hold_total else None,
        "holdout_invoices": hold_total["total"],
        "line_items_exact": items_ok / items_total if items_total else None,
        "validation_recall": flags_caught / flags_expected if flags_expected else None,
        "clean_invoices_flagged": clean_flagged / clean_invoices if clean_invoices else None,
        "cross_check_mismatches": len(mismatches),
        "planted_ledger_mismatch_caught": planted_caught,
        "seconds_mean": statistics.mean(all_times),
        "seconds_median": statistics.median(all_times),
        "seconds_p95": sorted(all_times)[int(0.95 * (len(all_times) - 1))],
        "seconds_by_kind": {k: statistics.mean(v) for k, v in timing.items()},
        "seconds_total": sum(all_times),
        "pages": pages_total,
        "extracted_by": dict(
            __import__("collections").Counter(i.method for r in runs for i in r["doc"].invoices)
        ),
        "extractor": settings.llm_provider if settings.llm_provider not in ("", "none") else "rules",
        "errors_sample": errors[:40],
    }
    Path(args.json).parent.mkdir(parents=True, exist_ok=True)
    Path(args.json).write_text(json.dumps(result, indent=2), encoding="utf-8")
    Path(args.report).write_text(render(result, field_total), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "errors_sample"}, indent=2))
    session.close()


def render(r: dict, field_total) -> str:
    lines = [
        "# Evaluation report",
        "",
        f"Extractor: **{r['extractor']}**. All numbers below were measured by `scripts/evaluate.py` "
        "on the dataset made by `scripts/make_dataset.py` (seed 7). Re-run both to reproduce.",
        "",
        "## Summary",
        "",
        "| Metric | Result |",
        "|---|---|",
        f"| Documents processed | {r['documents']} ({r['pages']} pages or sheets) |",
        f"| Document success rate | {r['success_rate']:.1%} |",
        f"| Document failure rate | {r['failure_rate']:.1%} |",
        f"| Corrupted files rejected cleanly | {r['corrupt_files_rejected']} |",
        f"| Invoices found / expected | {r['invoice_detection']} |",
        f"| Field accuracy, known layouts | {r['overall_field_accuracy']:.1%} |",
        f"| Field accuracy, held-out layout ({r['holdout_invoices']} invoices) | {r['holdout_overall']:.1%} |",
        f"| Invoices extracted by | {', '.join(f'{k}: {v}' for k, v in r['extracted_by'].items())} |",
        f"| Line items fully correct | {r['line_items_exact']:.1%} |",
        f"| Planted errors caught by validation | {r['validation_recall']:.1%} |",
        f"| Clean invoices wrongly sent to review | {r['clean_invoices_flagged']:.1%} |",
        f"| Planted ledger mismatch caught by cross-check | {'yes' if r['planted_ledger_mismatch_caught'] else 'no'} |",
        f"| Processing time per document | mean {r['seconds_mean']:.2f}s, median {r['seconds_median']:.2f}s, p95 {r['seconds_p95']:.2f}s |",
        f"| Total processing time | {r['seconds_total']:.1f}s |",
        "",
        "## Accuracy per field",
        "",
        "| Field | Accuracy | Invoices |",
        "|---|---|---|",
    ]
    for f, acc in r["field_accuracy"].items():
        lines.append(f"| {f} | {acc:.1%} | {field_total[f]} |")
    lines += ["", "## Held-out layout, accuracy per field", "", "| Field | Accuracy |", "|---|---|"]
    for f, acc in (r["holdout_field_accuracy"] or {}).items():
        lines.append(f"| {f} | {acc:.1%} |")
    lines += ["", "## Accuracy and speed per input type", "", "| Input | Field accuracy | Mean time |", "|---|---|---|"]
    for k, acc in sorted(r["accuracy_by_kind"].items()):
        lines.append(f"| {k} | {acc:.1%} | {r['seconds_by_kind'].get(k, 0):.2f}s |")
    lines += ["", "## Where it went wrong (sample)", ""]
    lines += [f"- {e}" for e in r["errors_sample"]] or ["- No errors."]
    return "\n".join(lines) + "\n"


def _sha(path: Path) -> str:
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == "__main__":
    main()
