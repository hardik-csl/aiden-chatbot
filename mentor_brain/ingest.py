import os
import sys
import shutil
from pathlib import Path
from langchain_community.document_loaders import PyPDFLoader, TextLoader, Docx2txtLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

# Make the package importable when this file is executed as a standalone script.
ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

try:
    from mentor_brain.embeddings import SimpleHashingEmbeddings
    from mentor_brain.vector_store import LocalVectorStore
except ModuleNotFoundError:  # pragma: no cover - standalone script fallback
    from embeddings import SimpleHashingEmbeddings
    from vector_store import LocalVectorStore


def build_vector_db():
    print("1. Loading documents from the knowledge_base folder...")
    current_dir = os.path.dirname(os.path.abspath(__file__))
    kb_path = os.path.join(current_dir, "knowledge_base")

    docs = []

    # 🧠 NEW: Loop through the folder and use the correct loader for each file type!
    for file_name in os.listdir(kb_path):
        file_path = os.path.join(kb_path, file_name)

        try:
            if file_name.endswith('.pdf'):
                loader = PyPDFLoader(file_path)
                docs.extend(loader.load())
                print(f"Loaded PDF: {file_name}")
            elif file_name.endswith('.txt'):
                loader = TextLoader(file_path, encoding='utf-8')
                docs.extend(loader.load())
                print(f"Loaded TXT: {file_name}")
            elif file_name.endswith('.docx'):
                loader = Docx2txtLoader(file_path)
                docs.extend(loader.load())
                print(f"Loaded DOCX: {file_name}")
        except Exception as e:
            print(f"❌ Failed to load {file_name}: {e}")

    print(f"\nTotal loaded: {len(docs)} document objects.")

    print("\n2. Splitting text into chunks...")
    text_splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=100)
    chunks = text_splitter.split_documents(docs)
    print(f"Created {len(chunks)} text chunks.")

    print("\n3. Generating embeddings and saving to ChromaDB...")
    embeddings = SimpleHashingEmbeddings()

    db_path = os.path.join(current_dir, "chroma_db")
    shutil.rmtree(db_path, ignore_errors=True)
    LocalVectorStore.from_documents(
        documents=chunks,
        embedding=embeddings,
        persist_directory=db_path
    )
    print(f"✅ Knowledge Base built successfully! Database saved in {db_path}")


if __name__ == "__main__":
    build_vector_db()
