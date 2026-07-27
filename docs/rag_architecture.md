# RAG Architecture

## Overview

The module uses two independent Retrieval-Augmented Generation (RAG) pipelines to supply context to the LLM:

| Pipeline | Script | Embeddings | Vector Store | Scope |
|----------|--------|------------|--------------|-------|
| HR Brain | `mentor_brain/ingest.py` | Custom MD5-based (384 dims) | `LocalVectorStore` (JSON-backed) | Company, HR, onboarding, policies |
| Sales Brain | `mentor_brain/ingest_sales.py` | HuggingFace `all-MiniLM-L6-v2` | `langchain_chroma.Chroma` (SQLite-backed) | Sales training, roleplay scenarios |

Both pipelines are invoked by `mentor_brain/graph.py` during LangGraph node execution.

---

## Document Ingestion Flow

```
Source Files
    ↓
[1] File Discovery
    ingest.py  → os.walk(knowledge_base/)   (recursive, supports subfolders)
    ingest_sales.py → os.walk(sales_data/)  (recursive, supports arbitrary nesting)
    ↓
[2] Text Extraction
    PDF  → pypdf / PyPDFLoader
    TXT  → utf-8 read / TextLoader
    DOCX → docx2txt / Docx2txtLoader
    CSV  → CSVLoader (sales only)
    ↓
[3] Chunking
    HR    → Fixed-size sliding window (1000 chars, 100 overlap)
    Sales → RecursiveCharacterTextSplitter (1000 chars, 150 overlap)
    ↓
[4] Metadata Injection
    HR    → source, relative_path, category, page_number (PDF), chunk_index
    Sales → source_file, relative_path, category, track, type, page_number, chunk_index
    ↓
[5] Embedding Generation
    HR    → ResilientEmbeddings.embed_documents()
    Sales → HuggingFaceEmbeddings.embed_documents()
    ↓
[6] Persistence
    HR    → mentor_brain/chroma_db/index.json
    Sales → mentor_brain/chroma_db_sales/ (ChromaDB SQLite + segments)
```

---

## Retrieval Flow

```
User Question
    ↓
graph.py: route_intent_node()
    ↓
[Agent Node] e.g., qa_agent, assistant_agent, sales_teacher_agent
    ↓
get_smart_pool_context() / get_sales_context() / get_rag_context()
    ↓
Vector Store Similarity Search
    HR:    LocalVectorStore.similarity_search(query, k=4)
    Sales: Chroma.similarity_search(query, k=10, filter={...})
    ↓
Merge / Sort / Deduplicate
    ↓
Context injected into SystemMessage
    ↓
LLM generates answer
```

### Retrieval Functions

| Function | Used By | Databases Queried | Filtering |
|----------|---------|-------------------|-----------|
| `get_rag_context(query)` | `policy_agent` | HR only | None |
| `get_sales_context(query, track, doc_type)` | `sales_teacher_agent`, `sales_quiz_agent`, `roleplay_agent` | Sales only | `track`, `type` |
| `get_smart_pool_context(query, state)` | `qa_agent`, `assistant_agent` | HR + Dept DB | `track` for sales DB |

---

## Metadata Schema

### HR Chunk Metadata

```json
{
    "source": "leave_policy.pdf",
    "relative_path": "knowledge_base/hr/leave_policy.pdf",
    "category": "hr",
    "page_number": 2,
    "chunk_index": 3
}
```

### Sales Chunk Metadata

```json
{
    "source_file": "odoo_sales_training.docx",
    "relative_path": "knowledge_base/sales/odoo/odoo_sales_training.docx",
    "category": "odoo",
    "track": "odoo",
    "type": "teaching",
    "page_number": null,
    "chunk_index": 0
}
```

---

## Knowledge Base Directory Layout

```
mentor_brain/
├── knowledge_base/              # HR documents (recursive)
│   ├── company/
│   │   ├── about.txt
│   │   ├── contact.txt
│   │   ├── locations.txt
│   │   └── website_pages.txt
│   ├── hr/
│   │   ├── Code_of_Conduct.pdf
│   │   ├── anti-discrimination-posh.pdf
│   │   ├── attendance_policy.pdf
│   │   ├── leave_policy.pdf
│   │   ├── general_employment_policies.txt
│   │   ├── consultation_info.txt
│   │   └── assests_equipement_polices.pdf
│   ├── onboarding/
│   │   ├── cslforce_platform_docs.docx
│   │   └── odoo_b2b_services.txt
│   ├── sales/
│   │   ├── odoo_industries.txt
│   │   └── services.txt
│   └── technical/
│       └── success_stories.txt
├── sales_data/                  # Sales documents (recursive)
│   ├── general/
│   ├── odoo/
│   ├── salesforce/
│   └── roleplay/
├── chroma_db/                   # HR vector store (JSON)
│   └── index.json
└── chroma_db_sales/             # Sales vector store (SQLite)
```

---

## Dependency Handling

- `docx2txt` is optional in `ingest.py`. If missing, DOCX files are skipped with a warning.
- PDF loaders (`pypdf`, `PyPDFLoader`) are required; failures are reported per-file.
- Unsupported extensions are logged and skipped.

---

## Extending the Pipeline

To add a new document category:
1. Create a subfolder under `knowledge_base/` (e.g., `knowledge_base/legal/`).
2. Place documents inside.
3. Re-run `python mentor_brain/ingest.py`.

The ingestion script automatically derives `category` from the immediate subfolder name and stores it in every chunk's metadata. No code changes required.
