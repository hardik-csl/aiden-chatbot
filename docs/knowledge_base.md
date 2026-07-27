# Knowledge Base

## Folder Structure

Knowledge base files are stored on disk at:

```
mentor_brain/
├── knowledge_base/              # HR / company documents
│   ├── company/                 # Company identity, contact, locations, web copy
│   ├── hr/                      # Policies, code of conduct, attendance, leaves
│   ├── onboarding/              # Portal setup, platform guides, services intro
│   ├── sales/                   # Sales industry info, service catalog
│   └── technical/               # Case studies, success stories
├── sales_data/                  # Sales training documents
│   ├── general/                 # General sales teaching materials
│   ├── odoo/                    # Odoo track-specific teaching materials
│   ├── salesforce/              # Salesforce track-specific teaching materials
│   └── roleplay/                # Live roleplay scenario documents
├── chroma_db/                   # HR vector embeddings (JSON index)
└── chroma_db_sales/             # Sales vector embeddings (SQLite)
```

### Category Definitions

| Category | Purpose | Example Files |
|----------|---------|---------------|
| `company` | Corporate identity and public information | `about.txt`, `contact.txt` |
| `hr` | Employment policies, conduct, attendance, leaves | `leave_policy.pdf`, `Code_of_Conduct.pdf` |
| `onboarding` | Portal setup, platform onboarding guides | `cslforce_platform_docs.docx` |
| `sales` | Industry overview, service catalog | `odoo_industries.txt` |
| `technical` | Case studies, success stories | `success_stories.txt` |

---

## Adding New Documents

1. **Place the file** in the appropriate subfolder under `mentor_brain/knowledge_base/`.
2. **Re-run ingestion**:
   ```bash
   cd /opt/csl-odoo/odoo/custom_addons/odoo_openai_chat/mentor_brain
   python ingest.py
   ```
3. **Verify** the file was indexed:
   ```bash
   cat chroma_db/index.json | python -m json.tool | grep "relative_path"
   ```

### Via Odoo UI

1. Log in as an Admin.
2. Go to **Aiden → Knowledge Base**.
3. Click **Upload** and select a document.
4. The file is saved to `knowledge_base/` and ingestion is triggered automatically.

---

## Supported Formats

| Format | Extension | HR Pipeline | Sales Pipeline |
|--------|-----------|-------------|----------------|
| PDF | `.pdf` | Yes (pypdf) | Yes (PyPDFLoader) |
| Plain Text | `.txt` | Yes | Yes (TextLoader) |
| Word | `.docx` | Yes (docx2txt, optional) | Yes (Docx2txtLoader) |
| CSV | `.csv` | No | Yes (CSVLoader) |

> **Note:** If `docx2txt` is not installed, the HR pipeline will skip `.docx` files with a warning instead of crashing.

---

## Rebuilding the Vector Database

### Full Rebuild (HR + Sales)

```bash
cd /opt/csl-odoo/odoo/custom_addons/odoo_openai_chat/mentor_brain
python ingest.py
python ingest_sales.py
```

### Single Document Re-ingest

In Odoo, open the document form view and click **Re-ingest**. This runs `ingest.py` which rebuilds the entire HR index. There is no per-document incremental ingestion.

---

## Metadata Reference

Every chunk stored in the vector database includes the following metadata:

| Field | Type | Description |
|-------|------|-------------|
| `source` | string | Original filename |
| `relative_path` | string | Path relative to `mentor_brain/` (e.g., `knowledge_base/hr/leave_policy.pdf`) |
| `category` | string | Immediate subfolder under `knowledge_base/` (e.g., `hr`) |
| `page_number` | int or null | PDF page number (1-based); `null` for non-PDFs |
| `chunk_index` | int | Zero-based index of the chunk within its source file |

Sales chunks additionally include:

| Field | Type | Description |
|-------|------|-------------|
| `source_file` | string | Filename |
| `track` | string | Sales track (`odoo`, `salesforce`, `general`) |
| `type` | string | Document type (`teaching`, `simulation`) |

---

## Troubleshooting

### Missing Dependencies

- **`docx2txt` not installed (HR):** Install with `pip install docx2txt`. Without it, `.docx` files are skipped.
- **`chromadb` / `sentence-transformers` not installed (Sales):** Install with `pip install chromadb sentence-transformers`.

### Empty or Stale Results

- Re-run the ingestion script after adding/removing files.
- Ensure the LLM prompt is not filtering by a category that doesn't exist in the metadata.

### File Name Collisions

If two files have the same name in different categories, the metadata `relative_path` and `category` fields ensure they remain distinct in the vector store. Deletion uses `relative_path` to avoid removing the wrong file.

---

## Retrieval Configuration

Retrieval behavior is controlled by `mentor_brain/retrieval_config.py`:

- `similarity_threshold`: Minimum cosine similarity for a chunk to be included (default: `0.25`).
- `enable_category_filter`: Automatically infer the relevant category from the user's question (default: `True`).
- `max_chunks_per_source`: Limit chunks from a single file to prevent dominance (default: `2`).
- `hr_top_k` / `sales_top_k` / `smart_pool_top_k`: Number of chunks to retrieve per database.

To change defaults, edit the `RetrievalConfig` dataclass in `mentor_brain/retrieval_config.py`.

### Category Inference

The system automatically infers the most relevant document category from the user's question using keyword heuristics. For example:

- "How do I apply for leave?" → `hr`
- "Where is the office?" → `company`
- "How do I set up my portal?" → `onboarding`

If no category matches, the system falls back to a global search across all categories.
