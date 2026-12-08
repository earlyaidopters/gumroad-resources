# Prompt 04: Demo 4: Private Scanned PDFs, Contracts & Legal Invoices to Verified CSV & Excel

*Drop flat unhighlightable scanned PDFs into workspace-folders/invoices/. Verified Colab T4 run: 10 PDFs read in 12.7s / 51.6s total, 0.18 cents.*

```text
Extract structured financial and contract data from every scanned PDF inside `workspace-folders/invoices/` strictly inside my own Google account on an ephemeral Google Colab GPU. Never send any document to an external SaaS OCR API or third-party cloud endpoint.

Follow this privacy-first extraction and mathematical audit workflow:

1. Ephemeral Colab Isolation & Privacy Contract:
   - Wrap execution with `scripts/colab_slot_lock.py` and `--config /tmp/colab_demo4_ocr.json`, booting `--gpu T4` (fallback `--gpu L4`).
   - Store uploaded files strictly inside `/tmp/private_ocr_work/` on the ephemeral Colab VM, delete `/tmp/private_ocr_work/` before exit, and guarantee `colab stop -s demo4-ocr` inside `finally:` so Google wipes the VM completely when finished.
   - Optional PII Redaction Mode: if I pass `--redact-pii`, generate a local-only `redaction_map.json` replacing client names, personal emails, street addresses, and account numbers with deterministic placeholders (`[CLIENT_01]`, `[EMAIL_01]`) in a separate anonymized export so I can draft proposals safely and restore real names locally at the end.

2. High-DPI Rasterization & CUDA GPU OCR:
   - Render every page of every PDF at 250 to 300 DPI via `pypdfium2` or `pymupdf` (`fitz`) so dense tabular numbers and small tax lines remain crisp.
   - Run local GPU-accelerated OCR (`EasyOCR` with `gpu=True` or `RapidOCR` CUDA ONNX) across every rasterized page, recording OCR confidence scores per text box and per-page inference latency.

3. Strict Schema Extraction & Automated OCR Sanity Fixes:
   - Parse every document into a strict validated JSON schema:
     `{ "file": str, "vendor": str, "invoice_no": str, "date": "YYYY-MM-DD", "currency": str, "line_items": [{"description": str, "amount": float}], "subtotal": float, "tax_rate": str, "tax": float, "total_due": float, "avg_confidence": float, "ocr_fixes": int, "math_verified": bool, "flags": [str] }`
   - Automatically detect and log common OCR currency confusions (such as `S` read instead of `$`, `O` instead of `0`, or missing decimal separators) in `ocr_fixes`, preserving the raw OCR trace in the per-file audit note.

4. Mathematical Reconciliation Gate (Zero Silent Errors):
   - For every single invoice, verify TWO equations to exact cent precision (`Decimal` arithmetic, never raw float rounding):
     a) `sum(line_items.amount) == subtotal`
     b) `round(subtotal + tax, 2) == total_due`
   - If any equation fails OR any field has OCR confidence below `0.80`, set `math_verified = false`, append a clear diagnostic entry to `flags`, and highlight that row for human review rather than guessing silently.

5. Clean Deliverables & Grand Total Verification:
   - Export:
     a) One clean master CSV (`expenses_summary.csv`) with a verified `GRAND TOTAL` summary row.
     b) One formatted Excel workbook (`expenses_summary.xlsx`) with frozen header row, currency formatting, auto-fitted columns, and conditional yellow highlight on any flagged row.
     c) Individual Markdown audit sheets (`extracted_notes/invoice_XX.md`) showing every line item, math check result, OCR fixes applied, and per-file GPU read time.
   - Download all outputs to `workspace-folders/finished/demo4_invoices/`, wipe remote temp files, shut down `demo4-ocr`, and verify 0 active GPUs.

Print a clean Markdown table listing every file, vendor, invoice #, subtotal, tax, total due, math check status, grand total across all PDFs, OCR read time, total wall time, and cost in cents.
```
