from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field, HttpUrl

from .infrai_pipeline import InfraiError, MarketplaceDocumentPipeline


class SellerAsset(BaseModel):
    asset_id: str = Field(min_length=1)
    order_id: str = Field(min_length=1)
    seller_id: str = Field(min_length=1)
    document_url: HttpUrl
    language: str = "eng"


class BuyerSearch(BaseModel):
    order_id: str = Field(min_length=1)
    query: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)


class AssetReceipt(BaseModel):
    asset_id: str
    order_id: str
    extracted_text: str
    handoff_state: str


class BuyerUpdate(BaseModel):
    order_id: str
    query: str
    matches: list[dict[str, Any]]
    handoff_state: str


def decide_handoff_state(extracted_text: str) -> str:
    return "ready_for_buyer_review" if extracted_text.strip() else "awaiting_documents"


def build_pipeline() -> MarketplaceDocumentPipeline:
    api_key = os.environ["INFRAI_API_KEY"]
    collection = os.environ.get("INFRAI_VECTOR_COLLECTION", "marketplace-documents")
    return MarketplaceDocumentPipeline(api_key=api_key, collection=collection)


@asynccontextmanager
async def lifespan(app: FastAPI):
    pipeline = build_pipeline()
    app.state.pipeline = pipeline
    yield
    await pipeline.close()


service = FastAPI(title="Marketplace document handoff", lifespan=lifespan)


def get_pipeline() -> MarketplaceDocumentPipeline:
    return service.state.pipeline


Pipeline = Annotated[MarketplaceDocumentPipeline, Depends(get_pipeline)]


@service.exception_handler(InfraiError)
async def infrai_error_handler(_request: Any, error: InfraiError):
    from fastapi.responses import JSONResponse

    caller_status = error.status_code if 400 <= error.status_code < 500 else 502
    return JSONResponse(
        status_code=caller_status,
        content={"error": {"code": error.code, "message": str(error)}},
    )


@service.post("/seller-assets", response_model=AssetReceipt)
async def ingest_seller_asset(asset: SellerAsset, pipeline: Pipeline) -> AssetReceipt:
    text = await pipeline.ocr(str(asset.document_url), asset.language)
    embedding = await pipeline.embed(text)
    await pipeline.index_document(
        asset_id=asset.asset_id,
        order_id=asset.order_id,
        seller_id=asset.seller_id,
        text=text,
        embedding=embedding,
    )
    return AssetReceipt(
        asset_id=asset.asset_id,
        order_id=asset.order_id,
        extracted_text=text,
        handoff_state=decide_handoff_state(text),
    )


@service.post("/buyer-updates/search", response_model=BuyerUpdate)
async def search_buyer_update(request: BuyerSearch, pipeline: Pipeline) -> BuyerUpdate:
    matches = await pipeline.search(request.query, request.order_id, request.top_k)
    if not matches:
        raise HTTPException(status_code=404, detail="No matching seller document")
    return BuyerUpdate(
        order_id=request.order_id,
        query=request.query,
        matches=matches,
        handoff_state="ready_for_buyer_review",
    )

