import gc
import json
import logging
import os
import sys
import argparse
from pathlib import Path

import torch
from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

from pypdf import PdfReader

try:
    import docx2txt
except Exception:  # pragma: no cover - optional dependency surface
    docx2txt = None

try:
    from .vector_store import LocalVectorStore
except ImportError:  # pragma: no cover - allows direct script execution
    from vector_store import LocalVectorStore

logger = logging.getLogger(__name__)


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


def _embed_with_oom_retry(embeddings, texts, batch_size, max_retries=4):
    current_batch = batch_size
    last_error = None
    for attempt in range(max_retries):
        if current_batch < 1:
            current_batch = 1
        try:
            batch_embeddings = embeddings.embed_documents(texts)
            return batch_embeddings
        except RuntimeError as exc:
            message = str(exc)
            if "Cannot allocate memory" in message or "can't allocate memory" in message:
                last_error = exc
                logger.warning(
                    "OOM during embedding (batch_size=%s, attempt=%s/%s): %s",
                    current_batch, attempt + 1, max_retries, message,
                )
                current_batch = max(1, current_batch // 2)
                gc.collect()
                continue
            raise
    raise RuntimeError(
        f"Embedding failed after {max_retries} OOM retries. Last error: {last_error}"
    ) from last_error


def build_vector_db(target_file: str | None = None):
    """Build vector database, optionally for a single file (incremental)."""
    print("1. Loading documents from the knowledge_base folder...")
    current_dir = os.path.dirname(os.path.abspath(__file__))
    kb_path = os.path.join(current_dir, "knowledge_base")

    if not os.path.isdir(kb_path):
        raise FileNotFoundError(f"Knowledge base folder not found: {kb_path}")

    docs: list[Document] = []

    if target_file:
        print(f"Incremental mode: Processing only {target_file}")
        file_path = os.path.join(kb_path, target_file)
        if not os.path.exists(file_path):
            found = False
            for root, _dirs, files in os.walk(kb_path):
                if target_file in files:
                    file_path = os.path.join(root, target_file)
                    found = True
                    break
            if not found:
                raise FileNotFoundError(f"Target file not found: {target_file}")

        relative_path = os.path.relpath(file_path, current_dir)
        category = _derive_category(os.path.relpath(file_path, kb_path))

        try:
            file_docs = _extract_documents(file_path, category, relative_path)
            docs.extend(file_docs)
        except Exception as exc:
            print(f"Failed to load {target_file}: {exc}")
            raise
    else:
        for root, _dirs, files in os.walk(kb_path):
            for file_name in files:
                file_path = os.path.join(root, file_name)
                relative_path = os.path.relpath(file_path, current_dir)
                category = _derive_category(os.path.relpath(file_path, kb_path))

                try:
                    file_docs = _extract_documents(file_path, category, relative_path)
                    docs.extend(file_docs)
                except Exception as exc:
                    print(f"Failed to load {file_name}: {exc}")

    print(f"\nTotal loaded: {len(docs)} document objects.")

    if not docs:
        print("No documents to process. Exiting.")
        return

    print("\n2. Splitting text into chunks...")
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks = text_splitter.split_documents(docs)
    print(f"Created {len(chunks)} text chunks.")

    db_path = os.path.join(current_dir, "chroma_db")

    if target_file:
        print("Incremental mode: Adding to existing vector store")
        try:
            index_path = os.path.join(db_path, "index.json")
            existing_records = []
            if os.path.exists(index_path):
                with open(index_path, "r", encoding="utf-8") as f:
                    existing_records = json.load(f)

            print("\n3. Generating embeddings in batches and saving to ChromaDB...")
            torch.set_num_threads(1)
            embeddings = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")

            batch_size = 4
            new_records = []
            for batch_start in range(0, len(chunks), batch_size):
                batch_end = min(batch_start + batch_size, len(chunks))
                batch_chunks = chunks[batch_start:batch_end]
                texts = [doc.page_content for doc in batch_chunks]
                try:
                    batch_embeddings = _embed_with_oom_retry(embeddings, texts, batch_size=batch_size)
                except RuntimeError as exc:
                    print(f"Failed to embed batch {batch_start + 1}-{batch_end}: {exc}")
                    raise

                for index, (doc, vector) in enumerate(zip(batch_chunks, batch_embeddings)):
                    new_records.append({
                        "id": str(len(existing_records) + batch_start + index),
                        "content": doc.page_content,
                        "metadata": doc.metadata or {},
                        "embedding": vector,
                    })

                del batch_chunks
                del texts
                del batch_embeddings
                gc.collect()

                print(f"  Processed batch {batch_start + 1}-{batch_end} of {len(chunks)} chunks")

            existing_records.extend(new_records)

            os.makedirs(db_path, exist_ok=True)
            with open(index_path, "w", encoding="utf-8") as f:
                json.dump(existing_records, f, ensure_ascii=False)

            print(f"Added {len(chunks)} new chunks to existing database (total: {len(existing_records)})")

            del existing_records
            del new_records
            del chunks
            del docs
            del embeddings
            gc.collect()
        except Exception as exc:
            print(f"Failed to add to existing DB: {exc}")
            raise
    else:
        print("\n3. Generating embeddings and saving to ChromaDB...")
        torch.set_num_threads(1)
        embeddings = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")
        vector_db = LocalVectorStore.from_documents(
            documents=chunks,
            embedding=embeddings,
            persist_directory=db_path
        )
        del embeddings
        gc.collect()

    print(f"Knowledge Base built successfully! Database saved in {db_path}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description="Build knowledge base vector database")
    parser.add_argument("--file", help="Specific file to process (incremental mode)")
    args = parser.parse_args()
    build_vector_db(target_file=args.file)
