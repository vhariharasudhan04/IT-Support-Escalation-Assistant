import os
import httpx


class LocalQwenEmbeddings:

    def __init__(self):
        self.url = os.getenv("OLLAMA_URL", "http://localhost:11434") + "/api/embed"
        self.model = "qwen3-embedding:0.6b"

    async def aembed_documents(self, texts):
        if not texts:
            return []

        async with httpx.AsyncClient(timeout=300) as client:
            response = await client.post(
                self.url,
                json={
                    "model": self.model,
                    "input": texts
                }
            )

            response.raise_for_status()
            vectors = response.json()["embeddings"]

            if len(vectors) != len(texts) or any(len(v) != 1024 for v in vectors):
                raise ValueError("Invalid embedding dimensions or count.")

            return vectors

    async def aembed_query(self, question):
        query = (
            "Instruct: Retrieve relevant passages that answer the question.\n"
            "Query: " + question
        )

        vectors = await self.aembed_documents([query])
        return vectors[0]