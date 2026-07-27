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
Retrieval Layer (mentor_brain/retrieval.py)
    ├── Category Inference (mentor_brain/category_inference.py)
    ├── Similarity Search with min_score threshold
    ├── Category-aware filtering (optional)
    ├── Deduplication (content hash + per-source limit)
    └── Source Citation Formatting
    ↓
Context injected into SystemMessage (with [Source: ...] headers)
    ↓
LLM generates answer
```

### Retrieval Functions

| Function | Used By | Databases Queried | Filtering |
|----------|---------|-------------------|-----------|
| `get_rag_context(query)` | `policy_agent` | HR only | Category-aware (auto-inferred) |
| `get_sales_context(query, track, doc_type)` | `sales_teacher_agent`, `sales_quiz_agent`, `roleplay_agent` | Sales only | `track`, `type` |
| `get_smart_pool_context(query, state)` | `qa_agent`, `assistant_agent` | HR + Dept DB | Category-aware + `track` for sales DB |

### New Internal Functions

| Function | Purpose |
|----------|---------|
| `get_category_filtered_context(query, state)` | Main orchestrator: infers category, queries both DBs, deduplicates, formats citations |
| `get_rag_context_with_sources(query)` | HR-only retrieval with citations |
| `get_sales_context_with_sources(query, track, doc_type)` | Sales-only retrieval with citations |
| `infer_category(query)` | Maps user query to knowledge_base subfolder using keyword heuristics + optional LLM fallback |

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

## Retrieval Configuration

All retrieval parameters are centralized in `mentor_brain/retrieval_config.py`:

```python
@dataclass(frozen=True)
class RetrievalConfig:
    hr_top_k: int = 4
    sales_top_k: int = 10
    smart_pool_top_k: int = 3
    similarity_threshold: float = 0.25
    enable_category_filter: bool = True
    category_inference_model: str = "default"
    category_confidence_threshold: float = 0.5
    enable_citations: bool = True
    dedup_near_threshold: float = 0.92
    max_chunks_per_source: int = 2
```

### Parameter Descriptions

| Parameter | Default | Description |
|-----------|---------|-------------|
| `hr_top_k` | 4 | Max chunks to retrieve from HR DB |
| `sales_top_k` | 10 | Max chunks to retrieve from Sales DB |
| `smart_pool_top_k` | 3 | Max chunks to return after merging HR + Sales |
| `similarity_threshold` | 0.25 | Minimum cosine similarity to include a chunk |
| `enable_category_filter` | True | Use category inference to filter HR DB |
| `category_inference_model` | "default" | "default" = keyword heuristics only; set to "llm" to enable LLM-based classification |
| `category_confidence_threshold` | 0.5 | Minimum confidence for category filter (LLM mode only) |
| `enable_citations` | True | Format chunks with `[Source: ...]` headers |
| `dedup_near_threshold` | 0.92 | Normalized content similarity for near-duplicate detection |
| `max_chunks_per_source` | 2 | Limit chunks from a single source file to prevent dominance |

---

## Source Citations

Every retrieved chunk is formatted with metadata headers before being injected into the LLM context:

```
[Source: leave_policy.pdf | category=hr | page=2]
<chunk text>

---

[Source: Code_of_Conduct.pdf | category=hr | page=5]
<chunk text>
```

This gives the LLM full traceability and enables future UI-level citation display.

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

## Category Inference

The `infer_category()` function maps a user query to the most relevant `knowledge_base/` subfolder:

1. **Keyword heuristic** (default): Matches query against synonym dictionaries per category
2. **LLM fallback** (optional): If `category_inference_model != "default"`, uses the LLM to classify
3. **Fallback**: Returns `"general"` if no match is found

Supported categories: `company`, `hr`, `onboarding`, `sales`, `technical`, `general`

---

## Dependency Handling

- `docx2txt` is optional in `ingest.py`. If missing, DOCX files are skipped with a warning.
- PDF loaders (`pypdf`, `PyPDFLoader`) are required; failures are reported per-file.
- Unsupported extensions are logged and skipped.

---

## Extending the Pipeline

### Adding a New Document Category

1. Create a subfolder under `knowledge_base/` (e.g., `knowledge_base/legal/`).
2. Place documents inside.
3. Re-run `python mentor_brain/ingest.py`.

The ingestion script automatically derives `category` from the immediate subfolder name and stores it in every chunk's metadata. No code changes required.

### Adding a New Department-Specific Knowledge Base

1. Create a new folder under `mentor_brain/` (e.g., `mentor_brain/it_knowledge_base/`).
2. Add an ingestion script or extend `ingest.py` to scan it.
3. Instantiate a new `LocalVectorStore` pointing to the new persist directory.
4. Add an entry to `DEPT_DB_MAP` in `graph.py`.

The retrieval layer already supports arbitrary department DBs via the `DEPT_DB_MAP` pattern.
