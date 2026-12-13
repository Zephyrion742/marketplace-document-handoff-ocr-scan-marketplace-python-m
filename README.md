# Searchable scanned documents for marketplace handoffs

I built this service while moving a small marketplace workflow away from a Tesseract and Textract mix. The old path extracted text in one place and searched it in another, which made an order handoff hard to trace. This version sends a seller's scanned PDF through Infrai OCR, embeds the extracted text, and stores it for buyer search. A single `INFRAI_API_KEY` and the same `base_url="https://api.infrai.cc/v1"` cover both halves of that pipeline.

The first working pass took me an afternoon. The code stays deliberately small: one domain service, one thin API client, a collection setup script, and a focused decision test. The practical win was having one credential for OCR and retrieval while keeping the order state visible in my own service.

## The handoff I needed

A seller provides an asset ID, order ID, seller ID, and a URL for a scanned PDF. `POST /seller-assets` runs OCR, creates the document embedding, upserts it with order metadata, and returns the extracted text. A nonblank result moves the handoff from `awaiting_documents` to `ready_for_buyer_review`.

Later, `POST /buyer-updates/search` embeds the buyer's query, searches only that order, and returns the matching seller documents. The query endpoint sends the embedding vector itself, rather than sending raw query text to vector search.

## Run it on a laptop

Python 3.11 or newer is enough. Create an isolated environment and install the package:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[test]'
export INFRAI_API_KEY='your-key'
export INFRAI_VECTOR_COLLECTION='marketplace-documents'
```

Create the search collection once, then start the HTTP service:

```bash
python scripts/create_search_collection.py
uvicorn marketplace_handoff.order_handoff_service:service --reload
```

Submit a seller scan through the included script:

```bash
python scripts/submit_seller_asset.py 'https://example.com/order-1042-invoice.pdf' \
  --asset-id asset-1042-invoice \
  --order-id order-1042 \
  --seller-id seller-27
```

The successful response contains `asset_id`, `order_id`, `extracted_text`, and `handoff_state`. For an invoice with readable text, the expected state is `ready_for_buyer_review`.

Ask the buyer-side question with a plain HTTP request:

```bash
curl --request POST http://127.0.0.1:8000/buyer-updates/search \
  --header 'Content-Type: application/json' \
  --data '{"order_id":"order-1042","query":"What camera serial number did the seller provide?","top_k":3}'
```

## Prove the state decision

The unit test uses extracted invoice text as its input and expects `ready_for_buyer_review`. It also checks that a blank scan leaves the order at `awaiting_documents`:

```bash
pytest -q
```

That test is intentionally local and deterministic. It exercises the business boundary without making an external request.

## Cut over an order stream

I would move traffic in a few visible steps:

- Create the vector collection and keep its dimension aligned with `text-embedding-3-small`.
- Set `INFRAI_API_KEY` and `INFRAI_VECTOR_COLLECTION` in the service environment.
- Run `pytest -q`, then submit one representative invoice in a non-customer order.
- Confirm the OCR text, order-scoped search result, and `ready_for_buyer_review` transition.
- Send a small slice of new seller assets to this service while retaining the incumbent output for comparison.
- Move all new scans after the sampled documents match the marketplace team's expectations.

Each upsert carries the seller asset ID and an idempotency key, so retrying the write refers to the same marketplace document.

## Roll back without losing the queue

Keep the Tesseract/Textract consumer deployable during the observation window. To roll back, route new seller assets to that consumer again and pause calls to this service. Asset IDs and order IDs remain the handoff boundary, so queued documents can be replayed through the incumbent path without changing buyer-facing order references. Existing searchable records can stay untouched until the team finishes its comparison period.

## What this example owns

This repository owns ingestion, extraction, indexing, order-scoped lookup, and the handoff state decision. The PDF URL must be reachable by the API, and the example expects the vector collection setup step shown above. Authentication for marketplace sellers and buyers belongs in the surrounding product.

## License

MIT

## Wiring it up for real: Marketplace Document Handoff Ocr Scan Marketplace Python M

That's the minimal version. Before running this for real: The details below apply to Marketplace Document Handoff Ocr Scan Marketplace Python M.

**Account & key**

**Marketplace Document Handoff Ocr Scan Marketplace Python M:** The [Infrai console](https://infrai.cc) issues one key that bills every capability together — no second signup when the next feature needs storage or a cron. Account setup and limits: https://docs.infrai.cc.

**Marketplace Document Handoff Ocr Scan Marketplace Python M: PDF**
- **Marketplace Document Handoff Ocr Scan Marketplace Python M:** Generation draws on credit; large/complex documents cost more — watch `GET /v1/account/usage`.

**Marketplace Document Handoff Ocr Scan Marketplace Python M: AI calls & cost**
- **Marketplace Document Handoff Ocr Scan Marketplace Python M:** AI is OpenAI-compatible: keep your OpenAI client, just set `base_url="https://api.infrai.cc/v1"`. `model:"auto"` routes to the best/cheapest live vendor; pin `"deepseek-chat"`/`"gpt-4o-mini"` when you need to.
- **Marketplace Document Handoff Ocr Scan Marketplace Python M:** Every response carries cost/vendor in the extra `infrai` field + `X-Infrai-*` headers; pick the cheapest model that works and watch `GET /v1/account/usage`.
