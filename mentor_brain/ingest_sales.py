import os
from langchain_community.document_loaders import PyPDFLoader, TextLoader, Docx2txtLoader, CSVLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_chroma import Chroma


def build_sales_vector_db():
    print("1. Loading documents from the sales_data folders...")
    current_dir = os.path.dirname(os.path.abspath(__file__))
    sales_base_path = os.path.join(current_dir, "sales_data")

    docs = []

    # Define the subfolders and the hidden "tags" we want to attach to their files
    subfolders = {
        "general": {"track": "general", "type": "teaching"},
        "odoo": {"track": "odoo", "type": "teaching"},
        "salesforce": {"track": "salesforce", "type": "teaching"},
        "roleplay": {"track": "general", "type": "simulation"}
    }

    # Loop through each subfolder
    for folder, base_metadata in subfolders.items():
        folder_path = os.path.join(sales_base_path, folder)

        # Skip if folder doesn't exist yet
        if not os.path.exists(folder_path):
            print(f"⚠️ Warning: Folder {folder_path} not found. Skipping.")
            continue

        for file_name in os.listdir(folder_path):
            file_path = os.path.join(folder_path, file_name)
            if os.path.isdir(file_path):
                continue

            # Smart Tagging: If a roleplay file says "odoo", tag it for the Odoo track!
            file_metadata = base_metadata.copy()
            if folder == "roleplay":
                if "odoo" in file_name.lower():
                    file_metadata["track"] = "odoo"
                elif "salesforce" in file_name.lower():
                    file_metadata["track"] = "salesforce"

            try:
                loaded_docs = []
                if file_name.endswith('.pdf'):
                    loader = PyPDFLoader(file_path)
                    loaded_docs = loader.load()
                elif file_name.endswith('.txt'):
                    loader = TextLoader(file_path, encoding='utf-8')
                    loaded_docs = loader.load()
                elif file_name.endswith('.docx'):
                    loader = Docx2txtLoader(file_path)
                    loaded_docs = loader.load()
                elif file_name.endswith('.csv'):
                    # NEW: Support for your Sales Q&A CSV files
                    loader = CSVLoader(file_path, encoding='utf-8')
                    loaded_docs = loader.load()
                else:
                    continue

                # INJECT METADATA: Attach the tags to every chunk of text
                for doc in loaded_docs:
                    doc.metadata.update(file_metadata)
                    doc.metadata["source_file"] = file_name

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

    # NEW: We save this in a completely separate database folder called "chroma_db_sales"
    db_path = os.path.join(current_dir, "chroma_db_sales")
    vector_db = Chroma.from_documents(
        documents=chunks,
        embedding=embeddings,
        persist_directory=db_path
    )
    print(f"🚀 Sales Knowledge Base built successfully! Database saved in {db_path}")


if __name__ == "__main__":
    build_sales_vector_db()