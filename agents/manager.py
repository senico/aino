import os
import json
import hashlib
import datetime
import logging
from database import get_db
from models import DBFileChecksum, DBServicenowRecord
from rag_engine import ingest_document, get_vectorstore

logger = logging.getLogger("AINO_Manager")

def calculate_checksum(file_path: str):
    """Calculates MD5 hash of a file."""
    hash_md5 = hashlib.md5()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            hash_md5.update(chunk)
    return hash_md5.hexdigest()

def ingest_site_directory(data_dir: str, site_id: str):
    """
    Scans a directory recursively, indexes new/modified files,
    and prunes deleted files from ChromaDB.
    """
    if not os.path.exists(data_dir):
        logger.warning(f"Ingestion directory does not exist yet: {data_dir}. Creating empty directory.")
        os.makedirs(data_dir, exist_ok=True)
        return

    db = next(get_db())
    logger.info(f"Scanning SharePoint directory for site '{site_id}': {data_dir}")
    
    ingested_count = 0
    skipped_count = 0
    files_on_disk = set()

    for root, dirs, files in os.walk(data_dir):
        dirs[:] = [d for d in dirs if not d.startswith('.')]
        for file in files:
            if file.startswith('.'):
                continue
                
            file_path = os.path.join(root, file)
            files_on_disk.add(file_path)
            current_hash = calculate_checksum(file_path)
            
            existing = db.query(DBFileChecksum).filter_by(file_path=file_path).first()
            
            if existing and existing.checksum == current_hash:
                skipped_count += 1
                continue

            ext = os.path.splitext(file_path)[1].lower()
            if ext in ['.txt', '.pdf', '.md', '.docx']:
                try:
                    ingest_document(file_path, site_id)
                    ingested_count += 1
                    
                    if existing:
                        existing.checksum = current_hash
                        existing.last_ingested = datetime.date.today()
                    else:
                        db_checksum = DBFileChecksum(
                            file_path=file_path,
                            site_id=site_id,
                            checksum=current_hash,
                            last_ingested=datetime.date.today()
                        )
                        db.add(db_checksum)
                    db.commit()
                except Exception as e:
                    logger.error(f"Failed to ingest document {file_path}: {e}")
            else:
                logger.debug(f"Skipping unsupported file type: {file}")

    # Pruning logic: remove documents from ChromaDB and SQLite metadata if deleted from directory
    db_records = db.query(DBFileChecksum).filter_by(site_id=site_id).all()
    pruned_count = 0
    vectorstore = get_vectorstore(site_id)
    
    for r in db_records:
        # Check if the record belongs to the data_dir we are currently scanning
        if r.file_path.startswith(data_dir) and r.file_path not in files_on_disk:
            logger.warning(f"File removed from SharePoint, pruning RAG index: {r.file_path}")
            try:
                # Delete chunks matching this source file from ChromaDB
                vectorstore.delete(where={"source": r.file_path})
                db.delete(r)
                pruned_count += 1
            except Exception as e:
                logger.error(f"Failed to prune file {r.file_path} from RAG index: {e}")
                
    if pruned_count > 0:
        db.commit()
        logger.info(f"Pruned {pruned_count} deleted file(s) from ChromaDB and SQLite metadata.")

    logger.info(f"Ingestion completed for site {site_id}. Ingested: {ingested_count}, Skipped: {skipped_count}")

def ingest_servicenow_records(site_id: str):
    """
    Simulates pulling RITMs and Change Requests from ServiceNow for the given site.
    Reads from mock_data/{site_id}/servicenow_records.json.
    """
    mock_file = f"mock_data/{site_id}/servicenow_records.json"
    if not os.path.exists(mock_file):
        logger.info(f"No ServiceNow registry file found at {mock_file}. Skipping ServiceNow sync.")
        return

    db = next(get_db())
    try:
        with open(mock_file, "r") as f:
            records = json.load(f)
        
        # Clear existing records for this site to ensure fresh sync
        db.query(DBServicenowRecord).filter_by(site_id=site_id).delete()
        
        for r in records:
            db_record = DBServicenowRecord(
                site_id=site_id,
                record_type=r.get("record_type", "CHANGE"),
                number=r.get("number"),
                short_description=r.get("short_description", ""),
                status=r.get("status", "Approved"),
                device_hostname=r.get("device_hostname"),
                assigned_to=r.get("assigned_to", "N/A"),
                summary_notes=r.get("summary_notes", "No summary notes available for this ticket.")
            )
            db.merge(db_record)
        db.commit()
        logger.info(f"Synced {len(records)} ServiceNow change/request records for site {site_id}.")
    except Exception as e:
        logger.error(f"Error syncing ServiceNow records for site {site_id}: {e}")
