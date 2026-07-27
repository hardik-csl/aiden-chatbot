import logging
import os
from pathlib import Path

from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

try:
    from .embeddings import get_embeddings
    from .vector_store import LocalVectorStore
except ImportError:  # pragma: no cover - allows direct script execution
    from embeddings import get_embeddings
    from vector_store import LocalVectorStore


logger = logging.getLogger(__name__)

_SUPPORTED_EXTENSIONS = {
    '.pdf': ('track', 'teaching'),
    '.txt': ('track', 'teaching'),
    '.docx': ('track', 'teaching'),
    '.csv': ('track', 'teaching'),
}


def _infer_metadata_from_path(file_path: str, base_path: str) -> dict:
    relative = os.path.relpath(file_path, base_path)
    parts = Path(relative).parts
    category = parts[0] if parts else "general"

    track = category.lower()
    doc_type = "teaching"
    if category.lower() == "roleplay":
        doc_type = "simulation"

    return {
        "track": track,
        "type": doc_type,
        "category": category,
        "relative_path": relative,
    }


def build_sales_vector_db():
    print("1. Loading documents from the sales_data folders...")
    current_dir = os.path.dirname(os.path.abspath(__file__))
    sales_base_path = os.path.join(current_dir, "sales_data")

    if not os.path.isdir(sales_base_path):
        print(f"Warning: Folder {sales_base_path} not found. Skipping.")
        return

    docs: list[Document] = []

    for root, _dirs, files in os.walk(sales_base_path):
        for file_name in files:
            file_path = os.path.join(root, file_name)
            extension = Path(file_path).suffix.lower()

            if extension not in _SUPPORTED_EXTENSIONS:
                logger.warning("Skipping unsupported file: %s", file_path)
                continue

            track, doc_type = _SUPPORTED_EXTENSIONS[extension]
            file_metadata = _infer_metadata_from_path(file_path, sales_base_path)
            file_metadata["source_file"] = file_name

            if file_metadata["category"].lower() == "roleplay":
                if "odoo" in file_name.lower():
                    file_metadata["track"] = "odoo"
                elif "salesforce" in file_name.lower():
                    file_metadata["track"] = "salesforce"

            try:
                loaded_docs: list[Document] = []
                if extension == '.pdf':
                    from pypdf import PdfReader
                    reader = PdfReader(file_path)
                    for page_number, page in enumerate(reader.pages, start=1):
                        text = (page.extract_text() or "").strip()
                        if text:
                            loaded_docs.append(Document(
                                page_content=text,
                                metadata={**file_metadata, "page_number": page_number},
                            ))
                elif extension == '.txt':
                    with open(file_path, "r", encoding="utf-8") as handle:
                        text = handle.read().strip()
                    if text:
                        loaded_docs.append(Document(
                            page_content=text,
                            metadata=file_metadata,
                        ))
                elif extension == '.docx':
                    try:
                        import docx2txt
                        text = (docx2txt.process(file_path) or "").strip()
                        if text:
                            loaded_docs.append(Document(
                                page_content=text,
                                metadata=file_metadata,
                            ))
                    except Exception as exc:
                        print(f"Failed to load DOCX {file_name}: {exc}")
                        continue
                elif extension == '.csv':
                    with open(file_path, "r", encoding="utf-8") as handle:
                        text = handle.read().strip()
                    if text:
                        loaded_docs.append(Document(
                            page_content=text,
                            metadata=file_metadata,
                        ))

                docs.extend(loaded_docs)
                print(f"Loaded {file_name} -> Tagged as: {file_metadata}")

            except Exception as e:
                print(f"Failed to load {file_name}: {e}")

    print(f"\nTotal loaded: {len(docs)} document objects.")

    print("\n2. Splitting text into chunks...")
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks = text_splitter.split_documents(docs)
    print(f"Created {len(chunks)} text chunks.")

    print("\n3. Generating embeddings and saving to Sales ChromaDB...")
    embeddings = get_embeddings()

    db_path = os.path.join(current_dir, "chroma_db_sales")
    vector_db = LocalVectorStore.from_documents(
        documents=chunks,
        embedding=embeddings,
        persist_directory=db_path
    )
    print(f"Sales Knowledge Base built successfully! Database saved in {db_path}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    build_sales_vector_db()
