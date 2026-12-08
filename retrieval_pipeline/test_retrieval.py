import asyncio

from retrieval_pipeline.knowledge_retriever import retrieve_knowledge
from retrieval_pipeline.source_manager import format_sources


async def main():
    question = "My company VPN is not connecting on Windows 11."
    documents = await retrieve_knowledge(question)

    for document in documents:
        print("\nText:", document["text"])
        print("Score:", document["score"])

    print("\nSources:", format_sources(documents))


if __name__ == "__main__":
    asyncio.run(main())