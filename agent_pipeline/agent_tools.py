import asyncio
import json
from pathlib import Path    
from iat_agent.lambdas.lambda_type import LambdaFunction
from retrieval_pipeline.knowledge_retriever import retrieve_knowledge
from pydantic import BaseModel, Field
from typing import Literal
from agent_pipeline.session_manager import HelpdeskSession

class SearchKnowledgeInput(BaseModel):
    question: str = Field(
        min_length=1,
        description="Employee's IT troubleshooting question."
    )
class SearchKnowledge(LambdaFunction):

    def __call__(self, question: str) -> str:

        documents = asyncio.run(
            retrieve_knowledge(question, limit=3)
        )

        # Return results to the agent
        if not documents:
            return json.dumps({
                "status": "NO_RESULTS",
                "results": []
            })

        return json.dumps({
            "status": "FOUND",
            "results": documents
        }, ensure_ascii=False)

class DocumentSectionInput(BaseModel):
    document_id: str = Field(
        min_length=1,
        description="Document ID returned by knowledge retrieval."
    )

    page_number: int = Field(
        ge=1,
        description="Original PDF page number."
    )


class GetDocumentSection(LambdaFunction):

    def __call__(self, document_id: str, page_number: int) -> str:

        # Locate the processed knowledge-base documents
        base_dir = Path(__file__).resolve().parent.parent
        processed_dir = base_dir / "knowledge-base" / "processed"

        document_path = processed_dir / f"{document_id}.pages.json"

        # Check whether the document exists
        if not document_path.is_file():
            return json.dumps({
                "status": "NOT_FOUND",
                "message": "Document not found."
            })

        # Load the cleaned document
        with open(document_path, encoding="utf-8") as file:
            document = json.load(file)

        # Find the requested original PDF page
        for page in document.get("pages", []):

            if page["original_page"] == page_number:

                return json.dumps({
                    "status": "FOUND",
                    "document_id": document_id,
                    "original_page": page_number,
                    "source_file": document.get("original_filename", ""),
                    "source_reference": document.get("source_reference", ""),
                    "text": page["text"]
                }, ensure_ascii=False)

        return json.dumps({
            "status": "NOT_FOUND",
            "message": "Requested page not found."
        })
        
class RecordOutcomeInput(BaseModel):
    step_id: str = Field(
        min_length=1,
        description="Existing troubleshooting step ID."
    )

    result: Literal["SUCCESS", "FAILURE", "SKIPPED"] = Field(
        description="Outcome explicitly reported by the employee."
    )

    notes: str = Field(
        default="",
        description="Employee-reported details only."
    )


class EscalationSummaryInput(BaseModel):
    """The escalation tool reads information from the session."""
    pass

class RecordTroubleshootingOutcome(LambdaFunction):

    def __call__(
        self,
        step_id: str,
        result: str,
        notes: str = ""
    ) -> str:

        if not isinstance(self.config, HelpdeskSession):
            raise RuntimeError(
                "Outcome tool has no active conversation session."
            )

        receipt = self.config.record(
            step_id,
            result,
            notes
        )

        return json.dumps(
            receipt,
            ensure_ascii=False
        )


class PrepareEscalationSummary(LambdaFunction):

    def __call__(self) -> str:

        if not isinstance(self.config, HelpdeskSession):
            raise RuntimeError(
                "Escalation tool has no active conversation session."
            )

        receipt = self.config.prepare_summary()

        return json.dumps(
            receipt,
            ensure_ascii=False
        )