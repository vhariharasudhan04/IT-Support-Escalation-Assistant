import os
import json

from iat_common.db import OracleDB
from iat_common.models.database import IATDBConfig
from iat_rag_retrieval.retriever import IATRAGRetriever
from iat_rag_retrieval.models import RetrievalQueryConfig

from local_embeddings import LocalQwenEmbeddings


async def retrieve_knowledge(question, limit=3):

    embeddings = LocalQwenEmbeddings()
    query_vector = await embeddings.aembed_query(question)

    db = OracleDB(
        config=IATDBConfig(
            user=os.environ["IAT_IT_USER"],
            password=os.environ["IAT_IT_PASSWORD"],
            dsn=os.environ["IAT_IT_DSN"],
            min_pool_size=1,
            max_pool_size=2
        ),
        auth_config=None
    )

    try:
        query_config = RetrievalQueryConfig(
            query="""
                SELECT id AS CHUNK_ID,
                       text AS CONTENT,
                       1 - VECTOR_DISTANCE(
                           embedding,
                           TO_VECTOR(:query_vector, 1024, FLOAT32),
                           COSINE
                       ) AS SCORE,
                       metadata AS METADATA
                FROM IT_ESCALATION_EMBEDDINGS
                ORDER BY SCORE DESC, CHUNK_ID
                FETCH FIRST :result_limit ROWS ONLY
            """,
            params={
                "query_vector": json.dumps(query_vector),
                "result_limit": limit
            },
            id_col="CHUNK_ID",
            content_col="CONTENT",
            score_col="SCORE",
            additional_metadata_cols=["METADATA"],
            retrieval_method="semantic"
        )

        retriever = IATRAGRetriever(db=db)
        results = await retriever.fetch_result_single_retrieval(query_config)

        documents = []

        for result in results:
            metadata = result.result_metadata["METADATA"]

            if hasattr(metadata, "read"):
                metadata = metadata.read()

            if isinstance(metadata, (str, bytes)):
                metadata = json.loads(metadata)

            documents.append({
                "text": result.content,
                "score": result.score,
                "document_id": metadata["document_id"],
                "source_file": metadata["source_file"],
                "page_number": metadata["page_number"],
                "source_reference": metadata.get("source_reference", "")
            })

        return documents

    finally:
        await db.close(force=True)