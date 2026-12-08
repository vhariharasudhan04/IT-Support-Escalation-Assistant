import json
import hashlib
import re
from pathlib import Path
import fitz

BASE_DIR = Path(__file__).resolve().parent
DOCUMENTS_DIR = BASE_DIR / "documents"
PROCESSED_DIR = BASE_DIR / "processed"

PROCESSED_DIR.mkdir(exist_ok=True)

DOCUMENT_IDS = {
    "windows-vpn-connection.pdf": "VPN_001",
    "windows-installation-troubleshooting.pdf": "INSTALL_001",
    "microsoft-store-app-troubleshooting.pdf": "STORE_001",
    "work-account-access.pdf": "ACCOUNT_001",
    "work-account-verification.pdf": "VERIFY_001"
}


def calculate_hash(file_path):
    return hashlib.sha256(file_path.read_bytes()).hexdigest()


def clean_text(text, filename, page_number):

    # Remove navigation and footer pages from VPN document
    if filename == "windows-vpn-connection.pdf" and page_number in (1, 5):
        return ""
    
        # Clean installation troubleshooting document
    if filename == "windows-installation-troubleshooting.pdf":

        if page_number == 4:
            return ""

        if page_number == 1:
            text = text.split("Support\nMicrosoft 365")[0]

        if page_number == 3:
            text = text.split("Related links")[0]
            
    # Clean Microsoft Store troubleshooting document
    if filename == "microsoft-store-app-troubleshooting.pdf":

        # Skip navigation and footer pages
        if page_number in (1, 4):
            return ""

        # Remove Copilot suggestions from page 2
        if page_number == 2:
            text = text.split("Get help with Copilot")[0]

        # Remove repeated PDF header
        text = text.replace(
            "Fix problems with apps from Microsoft Store | Microsoft Support",
            ""
        )
    
        # Clean work account access document
    if filename == "work-account-access.pdf":

        if page_number in (1, 4):
            return ""

        if page_number == 3:
            text = text.split("See also")[0]

        text = text.replace(
            "Get back into your work or school account | Microsoft Support",
            ""
        )
        
        # Clean work account verification document
    if filename == "work-account-verification.pdf":

        if page_number in (1, 7):
            return ""

        if page_number == 6:
            text = text.split("What's new")[0]

        text = text.replace(
            "Troubleshoot verification code issues for work or school accounts | Microsoft Support",
            ""
        )
    # Normalize special spaces
    text = text.replace("\u00a0", " ")

    # Remove repeated timestamps
    text = re.sub(
        r"\d{1,2}/\d{1,2}/\d{2,4},\s*\d{1,2}:\d{2}\s*[AP]M",
        "",
        text
    )

    # Remove Microsoft Support URLs
    text = re.sub(
        r"https?://support\.microsoft\.com/\S+",
        "",
        text
    )

    # Remove repeated VPN page headers
    if filename == "windows-vpn-connection.pdf":
        text = text.replace(
            "Connect to a VPN in Windows | Microsoft Support",
            ""
        )

    # Remove PDF page counters
    text = re.sub(
        r"^\d+/\d+$",
        "",
        text,
        flags=re.MULTILINE
    )

    # Normalize whitespace
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def process_documents():

    sources_path = BASE_DIR / "sources.json"

    if sources_path.exists():
        with open(sources_path, encoding="utf-8") as file:
            existing_sources = {
                source["document_id"]: source
                for source in json.load(file)
            }
    else:
        existing_sources = {}

    NEW_DOCUMENTS = {
        "outlook-troubleshooting.pdf",
        "printer-troubleshooting.pdf"
    }

    for pdf_path in sorted(DOCUMENTS_DIR.glob("*.pdf")):
        if pdf_path.name not in NEW_DOCUMENTS:
            continue
        print(f"Processing: {pdf_path.name}")

        document_id = DOCUMENT_IDS.get(
            pdf_path.name,
            pdf_path.stem.upper().replace("-", "_")
        )

        pages = []

        with fitz.open(pdf_path) as pdf:

            for page_number, page in enumerate(pdf, start=1):

                text = clean_text(
                    page.get_text("text"),
                    pdf_path.name,
                    page_number
                )

                if text:
                    pages.append({
                        "original_page": page_number,
                        "text": text
                    })

        if not pages:
            print(f"Skipped empty document: {pdf_path.name}")
            continue

        processed_filename = f"{document_id}.pages.json"
        processed_path = PROCESSED_DIR / processed_filename

        source_reference = existing_sources.get(
            document_id, {}
        ).get("source_reference", "")

        processed_data = {
            "document_id": document_id,
            "original_filename": pdf_path.name,
            "source_reference": source_reference,
            "pages": pages
        }

        processed_path.write_text(
            json.dumps(
                processed_data,
                indent=2,
                ensure_ascii=False
            ),
            encoding="utf-8"
        )

        existing_sources[document_id] = {
            "document_id": document_id,
            "filename": pdf_path.name,
            "title": pdf_path.stem.replace("-", " ").title(),
            "source_reference": source_reference,
            "file_hash": calculate_hash(pdf_path),
            "hash_algorithm": "SHA256",
            "ingestion_file": f"processed/{processed_filename}",
            "ingestion_format": "reviewed_page_json",
            "ingestion_file_hash": calculate_hash(processed_path),
            "approval_status": "PENDING_REVIEW",
            "cleaned_review_status": "PENDING_REVIEW",
            "ingestion_hold": True,
            "retained_pdf_pages": [
                page["original_page"] for page in pages
            ]
        }

        print(f"Created: {processed_filename}")

    # Save all existing records, including unchanged documents
    sources_path.write_text(
        json.dumps(
            list(existing_sources.values()),
            indent=2,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    print("\nDocument preparation completed!")
    print(f"Total registered documents: {len(existing_sources)}")


if __name__ == "__main__":
    process_documents()