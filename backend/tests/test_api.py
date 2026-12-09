from app.config import settings
from samples import csv, digital_pdf, invoice, ledger_rows, png, xlsx


def upload(client, *files):
    return client.post("/api/documents", files=[("files", f) for f in files])


def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"


def test_upload_several_files_and_read_results(client):
    inv = invoice(11)
    r = upload(
        client,
        ("inv.pdf", digital_pdf(inv), "application/pdf"),
        ("photo.png", png(invoice(12)), "image/png"),
        ("ledger.csv", csv(ledger_rows([invoice(13), invoice(14)])), "text/csv"),
    )
    assert r.status_code == 201
    ids = [d["id"] for d in r.json()]
    assert len(ids) == 3

    status = client.get(f"/api/documents/{ids[0]}/status").json()
    assert status["status"] in ("done", "needs_review")

    detail = client.get(f"/api/documents/{ids[0]}").json()
    got = detail["invoices"][0]
    assert got["invoice_number"] == inv["invoice_number"]
    assert got["total"] == inv["total"]
    assert detail["events"][0]["stage"] == "started"

    ledger = client.get(f"/api/documents/{ids[2]}").json()
    assert len(ledger["invoices"]) == 2

    docs = client.get("/api/documents").json()
    assert docs["total"] == 3


def test_unsupported_type_is_rejected(client):
    r = upload(client, ("notes.docx", b"PK\x03\x04hello", "application/octet-stream"))
    assert r.status_code == 400


def test_corrupted_file_is_stored_as_failed_and_can_be_retried(client):
    r = upload(client, ("broken.pdf", b"%PDF-1.4\n" + b"\x00" * 300, "application/pdf"))
    doc = r.json()[0]
    status = client.get(f"/api/documents/{doc['id']}/status").json()
    assert status["status"] == "failed"
    assert status["error"]

    # Retrying a broken file is allowed but it fails again with the same clear reason.
    client.post(f"/api/documents/{doc['id']}/reprocess")
    assert client.get(f"/api/documents/{doc['id']}/status").json()["status"] == "failed"


def test_fake_extension_is_caught_at_upload(client):
    doc = upload(client, ("image.png", b"just text", "image/png")).json()[0]
    assert doc["status"] == "failed"
    assert "does not look like" in doc["error"]


def test_file_too_large(client, monkeypatch):
    monkeypatch.setattr(settings, "max_upload_mb", 0)
    r = upload(client, ("inv.pdf", digital_pdf(invoice(15)), "application/pdf"))
    assert r.status_code == 413


def test_manual_correction_is_audited_and_revalidated(client):
    inv = invoice(16, total=999.0)  # printed total does not add up
    doc = upload(client, ("inv.pdf", digital_pdf(inv), "application/pdf")).json()[0]
    invoice_id = client.get(f"/api/documents/{doc['id']}").json()["invoices"][0]["id"]
    before = client.get(f"/api/invoices/{invoice_id}").json()
    assert before["needs_review"]
    assert any(i["code"] == "total_mismatch" for i in before["issues"])

    correct_total = round(inv["subtotal"] + inv["tax"], 2)
    after = client.patch(f"/api/invoices/{invoice_id}", json={"total": correct_total}).json()
    assert after["total"] == correct_total
    assert after["corrected"]
    assert not any(i["code"] == "total_mismatch" for i in after["issues"])
    assert after["corrections"][0]["old_value"] == "999.0"


def test_correction_rejects_bad_values(client):
    doc = upload(client, ("inv.pdf", digital_pdf(invoice(17)), "application/pdf")).json()[0]
    invoice_id = client.get(f"/api/documents/{doc['id']}").json()["invoices"][0]["id"]
    assert client.patch(f"/api/invoices/{invoice_id}", json={"invoice_date": "someday"}).status_code == 422
    assert client.patch(f"/api/invoices/{invoice_id}", json={"currency": "DOLLARS"}).status_code == 422
    assert client.patch(f"/api/invoices/{invoice_id}", json={"unknown": 1}).status_code == 422


def test_keyword_filters(client):
    a, b = invoice(18, supplier_name="Apex IT Solutions"), invoice(19, supplier_name="Summit Cleaning Services")
    upload(client, ("a.pdf", digital_pdf(a), "application/pdf"), ("b.pdf", digital_pdf(b), "application/pdf"))
    r = client.get("/api/invoices", params={"supplier": "summit"}).json()
    assert r["total"] == 1 and r["items"][0]["supplier_name"] == "Summit Cleaning Services"
    r = client.get("/api/invoices", params={"q": a["invoice_number"]}).json()
    assert r["total"] == 1
    r = client.get("/api/invoices", params={"min_total": 10**9}).json()
    assert r["total"] == 0


def test_semantic_search_returns_ranked_results(client):
    upload(client, ("a.pdf", digital_pdf(invoice(20, supplier_name="Summit Cleaning Services")), "application/pdf"))
    results = client.get("/api/search", params={"q": "Summit Cleaning"}).json()["results"]
    assert results and results[0]["supplier_name"] == "Summit Cleaning Services"


def test_cross_check_endpoint(client):
    inv = invoice(21)
    rows = ledger_rows([inv])
    rows[0]["Total"] = inv["total"] + 100
    upload(
        client,
        ("inv.pdf", digital_pdf(inv), "application/pdf"),
        ("ledger.xlsx", xlsx({"Sheet1": rows}), "application/octet-stream"),
    )
    report = client.get("/api/cross-check").json()
    assert report["mismatches"] == 1


def test_reprocess_failed_endpoint(client):
    upload(client, ("broken.pdf", b"%PDF-1.4\n" + b"\x00" * 300, "application/pdf"))
    assert client.post("/api/documents/reprocess-failed").status_code == 200


def test_api_key_is_enforced_when_configured(client, monkeypatch):
    monkeypatch.setattr(settings, "api_key", "secret")
    assert client.get("/api/stats").status_code == 401
    assert client.get("/api/stats", headers={"X-API-Key": "secret"}).status_code == 200


def test_reset_is_off_by_default_and_clears_everything_when_on(client, monkeypatch):
    assert client.get("/api/health").json()["reset"] is False
    assert client.post("/api/reset").status_code == 403

    client.post("/api/documents", files=[("files", ("r.pdf", digital_pdf(invoice()), "application/pdf"))])
    monkeypatch.setattr(settings, "allow_reset", True)
    assert client.post("/api/reset").status_code == 200
    assert client.get("/api/stats").json()["documents"] == 0
