import os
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


def build_vector_db():
    print("1. Loading documents from the knowledge_base folder...")
    current_dir = os.path.dirname(os.path.abspath(__file__))
    kb_path = os.path.join(current_dir, "knowledge_base")

    docs = []

    # Load documents directly so this script does not depend on langchain_community.
    for file_name in os.listdir(kb_path):
        file_path = os.path.join(kb_path, file_name)

        try:
            if file_name.endswith('.pdf'):
                reader = PdfReader(file_path)
                text = "\n".join(page.extract_text() or "" for page in reader.pages).strip()
                if text:
                    docs.append(Document(page_content=text, metadata={"source": file_name}))
                print(f"Loaded PDF: {file_name}")
            elif file_name.endswith('.txt'):
                with open(file_path, "r", encoding="utf-8") as handle:
                    text = handle.read().strip()
                if text:
                    docs.append(Document(page_content=text, metadata={"source": file_name}))
                print(f"Loaded TXT: {file_name}")
            elif file_name.endswith('.docx'):
                if docx2txt is None:
                    raise RuntimeError("docx2txt is not installed.")
                text = (docx2txt.process(file_path) or "").strip()
                if text:
                    docs.append(Document(page_content=text, metadata={"source": file_name}))
                print(f"Loaded DOCX: {file_name}")
        except Exception as e:
            print(f"❌ Failed to load {file_name}: {e}")

    print(f"\nTotal loaded: {len(docs)} document objects.")

    print("\n2. Splitting text into chunks...")
    chunks = []
    for doc in docs:
        for chunk_text in _split_text(doc.page_content):
            chunks.append(Document(page_content=chunk_text, metadata=doc.metadata))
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
    build_vector_db()
