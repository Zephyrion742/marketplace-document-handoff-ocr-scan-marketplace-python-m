from __future__ import annotations

import asyncio
from typing import Any

import httpx
from openai import AsyncOpenAI


class InfraiError(Exception):
    def __init__(self, code: str, detail: dict[str, Any], status_code: int) -> None:
        super().__init__(detail.get("message", code))
        self.code = code
        self.detail = detail
        self.status_code = status_code


class MarketplaceDocumentPipeline:
    def __init__(
        self,
        api_key: str,
        collection: str,
        base_url="https://api.infrai.cc/v1",
        http: httpx.AsyncClient | None = None,
    ) -> None:
        self.collection = collection
        self._http = http or httpx.AsyncClient(timeout=60.0)
        self._owns_http = http is None
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._rest_root = base_url.removesuffix("/v1")
        self._openai = AsyncOpenAI(api_key=api_key, base_url=base_url)

    async def close(self) -> None:
        if self._owns_http:
            await self._http.aclose()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        headers = dict(self._headers)
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key

        for attempt in range(4):
            response = await self._http.request(
                method=method,
                url=f"{self._rest_root}{path}",
                headers=headers,
                json=body,
            )
            try:
                envelope = response.json()
            except ValueError:
                response.raise_for_status()
                raise RuntimeError("Infrai returned a non-JSON response")

            if response.status_code == 429 and attempt < 3:
                retry_after = response.headers.get("Retry-After")
                delay = float(retry_after) if retry_after else 0.5 * (2**attempt)
                await asyncio.sleep(delay)
                continue
            if not envelope.get("ok"):
                error = envelope.get("error") or {}
                raise InfraiError(
                    str(error.get("code", "INFRAI_REQUEST_REJECTED")),
                    error,
                    response.status_code,
                )
            if response.status_code >= 500:
                response.raise_for_status()
            return envelope.get("data") or {}
        raise RuntimeError("Infrai request retry budget exhausted")

    async def ocr(self, document_url: str, language: str) -> str:
        data = await self._request(
            "POST",
            "/v1/pdf/ocr",
            body={"pdf": document_url, "lang": language, "quality": "quality"},
        )
        job_id = data.get("job_id")
        while job_id and not data.get("text"):
            await asyncio.sleep(0.5)
            data = await self._request("GET", f"/v1/pdf/job/get/{job_id}")
        text = data.get("text")
        if not isinstance(text, str) or not text.strip():
            raise RuntimeError("OCR completed without extracted text")
        return text

    async def embed(self, text: str) -> list[float]:
        result = await self._openai.embeddings.create(
            model="text-embedding-3-small",
            input=text,
        )
        return result.data[0].embedding

    async def create_collection(self) -> None:
        await self._request(
            "POST",
            "/v1/vector/collection/create",
            body={
                "collection": self.collection,
                "dimension": 1536,
                "metric": "cosine",
                "metadata": {"purpose": "marketplace_order_handoff"},
            },
            idempotency_key=f"marketplace-collection:{self.collection}",
        )

    async def index_document(
        self,
        *,
        asset_id: str,
        order_id: str,
        seller_id: str,
        text: str,
        embedding: list[float],
    ) -> None:
        await self._request(
            "POST",
            "/v1/vector/upsert",
            body={
                "collection": self.collection,
                "vectors": [
                    {
                        "id": asset_id,
                        "embedding": embedding,
                        "metadata": {
                            "order_id": order_id,
                            "seller_id": seller_id,
                            "text": text,
                        },
                    }
                ],
            },
            idempotency_key=f"marketplace-asset:{asset_id}",
        )

    async def search(self, query: str, order_id: str, top_k: int) -> list[dict[str, Any]]:
        embedding = await self.embed(query)
        data = await self._request(
            "POST",
            "/v1/vector/query",
            body={
                "collection": self.collection,
                "embedding": embedding,
                "top_k": top_k,
                "filter": {"order_id": order_id},
                "include_metadata": True,
            },
        )
        matches = data.get("matches", [])
        return matches if isinstance(matches, list) else []
