import json
import hashlib
from pathlib import Path
from iat_rag_ingestion.components.parsers.parser_processor import ParserProcessor
from iat_rag_ingestion.models.document_models import DocumentStructure, ParsedDocument
from local_embeddings import LocalQwenEmbeddings
from iat_rag_ingestion.components.indexers.base import BaseIndexer
from iat_rag_ingestion.components.indexers.oracle_indexer import OracleVectorIndexer
from iat_rag_ingestion.core.core import IATIngestionPipeline

PROJECT_ROOT = Path(__file__).resolve().parents[1]
KNOWLEDGE_DIR = PROJECT_ROOT / "knowledge-base"


class DocumentValidator:

    def __init__(self):
        self.sources_file = KNOWLEDGE_DIR / "sources.json"
        self.documents_dir = KNOWLEDGE_DIR / "documents"
        self.processed_dir = KNOWLEDGE_DIR / "processed"

    def load_sources(self):
        with open(self.sources_file, encoding="utf-8") as file:
            return json.load(file)

    def calculate_hash(self, path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def validate_document(self, source):

        # Check document approval
        if (source["approval_status"] != "APPROVED"
                or source["cleaned_review_status"] != "APPROVED"
                or source["ingestion_hold"]):
            raise ValueError("Document is not approved for ingestion.")

        pdf_path = self.documents_dir / source["filename"]
        json_path = self.processed_dir / f"{source['document_id']}.pages.json"

        # Verify file integrity
        if (self.calculate_hash(pdf_path) != source["file_hash"]
                or self.calculate_hash(json_path) != source["ingestion_file_hash"]):
            raise ValueError("Document hash mismatch.")

        with open(json_path, encoding="utf-8") as file:
            document = json.load(file)

        if (document["document_id"] != source["document_id"]
                or document["original_filename"] != source["filename"]):
            raise ValueError("Document information mismatch.")

        if not document["pages"] or any(
            not page["text"].strip() for page in document["pages"]
        ):
            raise ValueError("Invalid document content.")

        return document

    def validate_all(self):
        for source in self.load_sources():
            self.validate_document(source)
            print(f"Validated: {source['document_id']}")


class ITDocumentParser(ParserProcessor):

    def _parse_document(self, raw_doc, config, logging_config=None):
        document_id = str(raw_doc.id)
        document_path = str(raw_doc.metadata["path"])

        try:
            validator = DocumentValidator()

            # Find the document in sources.json
            source = next(
                (
                    s for s in validator.load_sources()
                    if Path(s["ingestion_file"]).name == Path(document_path).name
                ),
                None
            )

            if source is None:
                raise ValueError("Document not registered.")

            # Validate and load document
            document = validator.validate_document(source)

            # Convert each page into an IAT DocumentStructure
            structures = [
                DocumentStructure(
                    structure_type="text",
                    content=page["text"],
                    metadata={
                        "document_id": source["document_id"],
                        "source_file": source["filename"],
                        "page_number": page["original_page"],
                        "source_reference": source["source_reference"]
                    }
                )
                for page in document["pages"]
            ]

            # Create IAT ParsedDocument
            parsed_document = ParsedDocument(
                id=raw_doc.id,
                structures=structures,
                metadata={
                    "document_id": source["document_id"],
                    "source_file": source["filename"]
                }
            )

            return document_id, document_path, parsed_document, None

        except Exception as error:
            return document_id, document_path, None, error
        

class OracleDocumentIndexer(OracleVectorIndexer):

    def __init__(self, config, db_config):
        BaseIndexer.__init__(self)
        self.stats = {
            "total_chunks": 0,
            "indexed_chunks": 0,
            "failed_chunks": 0
        }
        self.config = config
        self.db_config = db_config
        self.db_table_name = db_config.embeddings_table_name

        self.embeddings = LocalQwenEmbeddings()
        self.lexical_config = None
    async def _embed_documents_with_auth_retry(self, texts):
        return await self.embeddings.aembed_documents(texts)

    def _reload_embeddings_client(self):
        self.embeddings = LocalQwenEmbeddings()


class DocumentIngestionPipeline(IATIngestionPipeline):

    def with_parser(self):
        self._parser = ITDocumentParser(
            self.config_manager.parser_config,
            self.config_manager.validator_config,
            self._source_config,
            self.config_manager.logging_config
        )
        return self

    def with_indexer(self):
        config = self.config_manager.indexing_config
        db_config = self.config_manager.config.databases[
            config.vector_store
        ]

        self._indexer = OracleDocumentIndexer(config, db_config)
        return self
    
    
if __name__ == "__main__":
    validator = DocumentValidator()
    validator.validate_all()