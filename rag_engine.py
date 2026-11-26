import os
import logging
import warnings
warnings.filterwarnings("ignore", category=UserWarning, module="langchain_community")

from langchain_community.document_loaders import TextLoader, PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.embeddings.fastembed import FastEmbedEmbeddings
from langchain_community.vectorstores import Chroma

logger = logging.getLogger("AINO_RAGEngine")

CHROMA_DIR = os.path.join(os.path.dirname(__file__), 'chroma_data')

def get_vectorstore(site_id: str):
    safe_site_id = site_id.replace('-', '_').replace(' ', '_').lower()
    collection_name = f"site_{safe_site_id}"
    
    embeddings = FastEmbedEmbeddings(model_name="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
    
    vectorstore = Chroma(
        collection_name=collection_name,
        embedding_function=embeddings,
        persist_directory=CHROMA_DIR
    )
    return vectorstore

def ingest_document(file_path: str, site_id: str):
    logger.info(f"Indexing site document: {file_path} (Site: {site_id})")
    ext = os.path.splitext(file_path)[1].lower()
    
    if ext == '.pdf':
        loader = PyPDFLoader(file_path)
    else:
        loader = TextLoader(file_path, encoding='utf-8')
        
    docs = loader.load()

    text_splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
    splits = text_splitter.split_documents(docs)

    for split in splits:
        split.metadata["site_id"] = site_id

    # Idempotency: Delete existing chunks for this specific file before re-indexing
    vectorstore = get_vectorstore(site_id)
    vectorstore.delete(where={"source": file_path})
    
    vectorstore.add_documents(documents=splits)
    logger.info(f"Successfully ingested and indexed {file_path} for site {site_id}.")

def retrieve_context(query: str, site_id: str, k: int = 4):
    import chromadb
    client = chromadb.PersistentClient(path=CHROMA_DIR)
    safe_site_id = site_id.replace('-', '_').replace(' ', '_').lower()
    collection_name = f"site_{safe_site_id}"
    
    try:
        collection = client.get_collection(collection_name)
    except Exception:
        return "No matching HLD/LLD design guidelines found in SharePoint."
        
    from langchain_community.embeddings.fastembed import FastEmbedEmbeddings
    embeddings = FastEmbedEmbeddings(model_name="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
    query_vector = embeddings.embed_query(query)
    
    results = collection.query(
        query_embeddings=[query_vector],
        n_results=k
    )
    
    context_parts = []
    if results and "documents" in results and results["documents"]:
        documents = results["documents"][0]
        metadatas = results["metadatas"][0] if "metadatas" in results else []
        for doc_text, meta in zip(documents, metadatas):
            if not doc_text:
                continue
            source = os.path.basename(meta.get("source", "Unknown")) if meta else "Unknown"
            page = meta.get("page", "N/A") if meta else "N/A"
            if page != "N/A":
                page = int(page) + 1
            context_parts.append(f"[SOURCE: {source} | PAGE: {page}]\n\n{doc_text}")
            
    return "\n\n".join(context_parts)
