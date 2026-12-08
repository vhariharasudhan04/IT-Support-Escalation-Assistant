def format_sources(documents):

    sources = []

    for document in documents:

        source = {
            "document_id": document["document_id"],
            "filename": document["source_file"],
            "page": document["page_number"],
            "reference": document["source_reference"]
        }

        if source not in sources:
            sources.append(source)

    return sources