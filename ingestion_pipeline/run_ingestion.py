import asyncio
import os
from pathlib import Path

import oracledb

from ingestion_pipeline.document_ingestion import (
    DocumentValidator,
    DocumentIngestionPipeline
)

ROOT = Path(__file__).resolve().parents[1]


async def main():

    os.chdir(ROOT)

    print("Validating documents...")
    DocumentValidator().validate_all()

    # Step 3: Create the IAT ingestion pipeline
    pipeline = await (
        DocumentIngestionPipeline(
            config_path=ROOT / "ingestion_pipeline" / "ingestion_config.yaml"
        )
        .with_loader(source_name="reviewed_documents")
        .with_parser()
        .with_chunker()
        .with_indexer()
        .build()
    )

    print("Starting ingestion...")
    await pipeline.process_documents_in_batches()

    with oracledb.connect(
        user=os.environ["IAT_IT_USER"],
        password=os.environ["IAT_IT_PASSWORD"],
        dsn=os.environ["IAT_IT_DSN"]
    ) as connection:

        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) FROM IT_ESCALATION_EMBEDDINGS"
            )

            count = cursor.fetchone()[0]
            print(f"Total stored chunks: {count}")


if __name__ == "__main__":
    asyncio.run(main())