import logging
import os
from pathlib import Path

from langchain_community.document_loaders import PyPDFLoader, TextLoader, Docx2txtLoader, CSVLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_chroma import Chroma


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
        print(f"⚠️ Warning: Folder {sales_base_path} not found. Skipping.")
        return

    docs = []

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

            # Smart Tagging: If a roleplay file says "odoo", tag it for the Odoo track!
            if file_metadata["category"].lower() == "roleplay":
                if "odoo" in file_name.lower():
                    file_metadata["track"] = "odoo"
                elif "salesforce" in file_name.lower():
                    file_metadata["track"] = "salesforce"

            try:
                loaded_docs = []
                if extension == '.pdf':
                    loader = PyPDFLoader(file_path)
                    loaded_docs = loader.load()
                elif extension == '.txt':
                    loader = TextLoader(file_path, encoding='utf-8')
                    loaded_docs = loader.load()
                elif extension == '.docx':
                    loader = Docx2txtLoader(file_path)
                    loaded_docs = loader.load()
                elif extension == '.csv':
                    loader = CSVLoader(file_path, encoding='utf-8')
                    loaded_docs = loader.load()

                for doc in loaded_docs:
                    doc.metadata.update(file_metadata)

                docs.extend(loaded_docs)
                print(f"✅ Loaded {file_name} -> Tagged as: {file_metadata}")

            except Exception as e:
                print(f"❌ Failed to load {file_name}: {e}")

    print(f"\nTotal loaded: {len(docs)} document objects.")

    print("\n2. Splitting text into chunks...")
    text_splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)
    chunks = text_splitter.split_documents(docs)
    print(f"Created {len(chunks)} text chunks.")

    print("\n3. Generating embeddings and saving to Sales ChromaDB...")
    embeddings = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")

    db_path = os.path.join(current_dir, "chroma_db_sales")
    vector_db = Chroma.from_documents(
        documents=chunks,
        embedding=embeddings,
        persist_directory=db_path
    )
    print(f"🚀 Sales Knowledge Base built successfully! Database saved in {db_path}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    build_sales_vector_db()
