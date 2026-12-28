# Product: NyaAI

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Accountants and CAs who check documents for several MSME client businesses. Their clients' documents may be in English, Hindi or another Indian language.

## Product Purpose

Check a client's agreements and invoices against government rules, clause by clause, and show which clauses conflict with law, with quoted proof. It gives legal information, not legal advice. The professional makes the decision.

## Positioning

A clause audit across Indian languages: documents are translated to English, compared with versioned government provisions, and results are returned in the document's language. Law quotes are cut from stored text by code, never written by the model.

## Operating Context

Upload a document, confirm the extracted values, review the findings. Ask follow-up questions by text or voice. Review a new government notice, approve it, and see which client documents get an alert.

## Capabilities and Constraints

- Built: document upload and OCR, field extraction with human confirmation, payment-deadline check computed in code, cited Q&A with voice, manual notice triage with human approval, ChromaDB storage of law and user clauses.
- Built: the clause-by-clause audit (the lead feature) with reviewer rulings and a printable client report, at `/review/`.
- Not built yet: a notice scraper, per-client separation and login. User id is a plain string.
- A verdict never says "legal" just because no matching law was found; it says not covered or needs review.
- Existing backend: FastAPI, SQLite, ChromaDB, Sarvam services. The new web frontend is plain HTML, CSS and JavaScript in `web/`; upload, Q&A and alerts are still only in the Streamlit UI.
- Page images, audio and text excerpts are processed in Sarvam cloud. Aadhaar and PAN are masked in text before language-model calls. Uploaded originals are stored unencrypted.

## Evidence on Hand

- Synthetic Hindi purchase agreement: `demo/hindi_purchase_agreement.pdf`. Demo notice: `demo/notice.txt`.
- Three seed law provisions (one is a paraphrase to be verified) and the demo notice S.O. 5575(E).
- No real client documents, users, testimonials or accuracy figures. Do not invent them.

## Product Principles

1. Every finding shows its source quote and date of validity.
2. The human confirms extracted values and approves new law before it takes effect.
3. Uncertainty is stated plainly, never filled in.
4. Organise work around the professional reviewing many clients.

## Accessibility & Inclusion

Indian-language text must render correctly in results and input. No formal accessibility standard has been set.
