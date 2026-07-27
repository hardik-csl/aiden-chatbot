import logging
import os
from pathlib import Path

from langchain_core.documents import Document

from pypdf import PdfReader

try:
    import docx2txt
except Exception:  # pragma: no cover - optional dependency surface
    docx2txt = None

try:
    from .embeddings import get_embeddings
    from .vector_store import LocalVectorStore
except ImportError:  # pragma: no cover - allows direct script execution
    from embeddings import get_embeddings
    from vector_store import LocalVectorStore


logger = logging.getLogger(__name__)


def _split_text(text: str, *, chunk_size: int = 1000, chunk_overlap: int = 100):
    if not text:
        return []

    step = max(chunk_size - chunk_overlap, 1)
    chunks = []
    for start in range(0, len(text), step):
        chunk = text[start:start + chunk_size].strip()
        if chunk:
            chunks.append(chunk)
    return chunks


def _derive_category(relative_path: str) -> str:
    parts = Path(relative_path).parts
    return parts[0] if parts else "general"


def _extract_documents(file_path: str, category: str, relative_path: str) -> list[Document]:
    docs: list[Document] = []
    file_name = Path(file_path).name

    if file_path.endswith('.pdf'):
        reader = PdfReader(file_path)
        for page_number, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                docs.append(Document(
                    page_content=text,
                    metadata={
                        "source": file_name,
                        "relative_path": relative_path,
                        "category": category,
                        "page_number": page_number,
                    },
                ))
        logger.info("Loaded PDF: %s (%d pages)", file_name, len(reader.pages))

    elif file_path.endswith('.txt'):
        with open(file_path, "r", encoding="utf-8") as handle:
            text = handle.read().strip()
        if text:
            docs.append(Document(
                page_content=text,
                metadata={
                    "source": file_name,
                    "relative_path": relative_path,
                    "category": category,
                },
            ))
        logger.info("Loaded TXT: %s", file_name)

    elif file_path.endswith('.docx'):
        if docx2txt is None:
            logger.warning("Skipping DOCX %s: docx2txt is not installed.", file_name)
            return docs
        text = (docx2txt.process(file_path) or "").strip()
        if text:
            docs.append(Document(
                page_content=text,
                metadata={
                    "source": file_name,
                    "relative_path": relative_path,
                    "category": category,
                },
            ))
        logger.info("Loaded DOCX: %s", file_name)

    else:
        logger.warning("Skipping unsupported file: %s", file_path)

    return docs


def build_vector_db():
    print("1. Loading documents from the knowledge_base folder...")
    current_dir = os.path.dirname(os.path.abspath(__file__))
    kb_path = os.path.join(current_dir, "knowledge_base")

    if not os.path.isdir(kb_path):
        raise FileNotFoundError(f"Knowledge base folder not found: {kb_path}")

    docs: list[Document] = []

    for root, _dirs, files in os.walk(kb_path):
        for file_name in files:
            file_path = os.path.join(root, file_name)
            relative_path = os.path.relpath(file_path, current_dir)
            category = _derive_category(os.path.relpath(file_path, kb_path))

            try:
                file_docs = _extract_documents(file_path, category, relative_path)
                docs.extend(file_docs)
            except Exception as exc:
                print(f"❌ Failed to load {file_name}: {exc}")

    print(f"\nTotal loaded: {len(docs)} document objects.")

    print("\n2. Splitting text into chunks...")
    chunks: list[Document] = []
    chunk_index = 0
    for doc in docs:
        source = doc.metadata.get("source", "unknown")
        for chunk_text in _split_text(doc.page_content):
            chunk_metadata = dict(doc.metadata)
            chunk_metadata["chunk_index"] = chunk_index
            chunks.append(Document(page_content=chunk_text, metadata=chunk_metadata))
            chunk_index += 1
    print(f"Created {len(chunks)} text chunks.")

    print("\n3. Generating embeddings and saving to ChromaDB...")
    embeddings = get_embeddings()

    db_path = os.path.join(current_dir, "chroma_db")
    vector_db = LocalVectorStore.from_documents(
        documents=chunks,
        embedding=embeddings,
        persist_directory=db_path
    )
    print(f"✅ Knowledge Base built successfully! Database saved in {db_path}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    build_vector_db()
