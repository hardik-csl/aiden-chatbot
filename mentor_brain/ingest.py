import os
import logging

# Limit parallelism in native thread pools (Rust/Rayon, OpenMP) to avoid Resource temporarily unavailable
# errors in constrained environments like containers or CI by defaulting to single-threaded
os.environ.setdefault('RAYON_NUM_THREADS', '1')
os.environ.setdefault('OMP_NUM_THREADS', '1')
os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
os.environ.setdefault('MKL_NUM_THREADS', '1')

from langchain_community.document_loaders import PyPDFLoader, TextLoader, Docx2txtLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_chroma import Chroma

# Embedding backends (try local HF first, fallback to OpenAI if available)
try:
    from langchain_community.embeddings import HuggingFaceEmbeddings
except Exception:
    HuggingFaceEmbeddings = None

try:
    from langchain.embeddings import OpenAIEmbeddings
except Exception:
    OpenAIEmbeddings = None

_logger = logging.getLogger(__name__)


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
    # Select embedding backend: prefer HF local model, but if OPENAI_API_KEY is set or HF unavailable,
    # fall back to OpenAI embeddings to avoid heavy model loads on constrained hosts.
    embeddings = None
    use_openai = bool(os.environ.get('OPENAI_API_KEY'))

    if not use_openai and HuggingFaceEmbeddings is not None:
        try:
            embeddings = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")
        except Exception as exc:
            _logger.warning("HuggingFaceEmbeddings init failed, will try OpenAIEmbeddings if available: %s", exc)
            embeddings = None

    if embeddings is None:
        if OpenAIEmbeddings is not None and (use_openai or os.environ.get('FORCE_OPENAI_EMBEDDINGS')):
            _logger.info("Using OpenAI embeddings as a fallback to avoid local model memory pressure.")
            embeddings = OpenAIEmbeddings()
        else:
            # Last resort: if HF class exists but failed, re-raise with guidance
            if HuggingFaceEmbeddings is None:
                raise RuntimeError("HuggingFaceEmbeddings is not available; install langchain-community or configure OPENAI_API_KEY to use OpenAIEmbeddings.")
            raise RuntimeError("Failed to initialize any embeddings backend. Set OPENAI_API_KEY to use OpenAIEmbeddings or ensure local HF models can be loaded.")

    db_path = os.path.join(current_dir, "chroma_db")
    try:
        vector_db = Chroma.from_documents(
            documents=chunks,
            embedding=embeddings,
            persist_directory=db_path
        )
    except (RuntimeError, MemoryError) as exc:
        _logger.exception("Embedding generation failed: %s", exc)
        # If we tried HF, attempt OpenAI fallback once
        if OpenAIEmbeddings is not None and not isinstance(embeddings, OpenAIEmbeddings):
            _logger.info("Retrying embeddings generation using OpenAIEmbeddings due to failure.")
            embeddings = OpenAIEmbeddings()
            vector_db = Chroma.from_documents(
                documents=chunks,
                embedding=embeddings,
                persist_directory=db_path
            )
        else:
            raise
    print(f"✅ Knowledge Base built successfully! Database saved in {db_path}")


if __name__ == "__main__":
    build_vector_db()