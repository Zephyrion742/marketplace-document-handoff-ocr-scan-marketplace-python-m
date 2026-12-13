import asyncio
import os

from marketplace_handoff.infrai_pipeline import MarketplaceDocumentPipeline


async def create() -> None:
    pipeline = MarketplaceDocumentPipeline(
        api_key=os.environ["INFRAI_API_KEY"],
        collection=os.environ.get("INFRAI_VECTOR_COLLECTION", "marketplace-documents"),
    )
    try:
        await pipeline.create_collection()
        print(f"Created vector collection: {pipeline.collection}")
    finally:
        await pipeline.close()


if __name__ == "__main__":
    asyncio.run(create())

