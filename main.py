import os
import argparse
import json
import time
import logging
from dotenv import load_dotenv

# Configure logging to console and rotating file
from logging.handlers import RotatingFileHandler
os.makedirs("logs", exist_ok=True)

log_formatter = logging.Formatter('%(asctime)s [%(levelname)s] %(name)s: %(message)s', datefmt='%Y-%m-%d %H:%M:%S')

# File handler (logs/aino.log)
file_handler = RotatingFileHandler('logs/aino.log', maxBytes=5*1024*1024, backupCount=5)
file_handler.setFormatter(log_formatter)
file_handler.setLevel(logging.INFO)

# Console handler (standard error)
console_handler = logging.StreamHandler()
console_handler.setFormatter(log_formatter)
console_handler.setLevel(logging.INFO)

root_logger = logging.getLogger()
root_logger.setLevel(logging.INFO)
root_logger.addHandler(file_handler)
root_logger.addHandler(console_handler)

logger = logging.getLogger("AINO_Main")

load_dotenv()

from database import init_db
from agents.manager import ingest_site_directory, ingest_servicenow_records
from agents.cisco_aci import audit_cisco_aci
from agents.cisco_nexus import audit_cisco_nexus
from agents.palo_alto import audit_palo_alto
from agents.f5 import audit_f5
from agents.cisco_ios_switch import audit_cisco_ios_switch
from agents.cisco_ios_router import audit_cisco_ios_router
from agents.orchestrator import run_orchestrator

def run_site_audit_cycle(site_id: str, site_info: dict, devices: list, common_folders: list, config: dict):
    logger.info(f"========== Starting Audit Cycle for Site: {site_id} ({site_info.get('site_name')}) ==========")
    
    # 1. Ingest Design Documentation (SharePoint / Local folders)
    sharepoint_folders = site_info.get("sharepoint_folders", [])
    for folder in sharepoint_folders:
        if folder:
            ingest_site_directory(folder, site_id)
            
    # 1a. Ingest Common Design/Standard Documentation (Shared across sites)
    for folder in common_folders:
        if folder:
            ingest_site_directory(folder, site_id)
        
    # 1b. Ingest ServiceNow tickets (RITMs & Changes)
    ingest_servicenow_records(site_id)

        
    # 2. Run device specialized audits
    site_devices = [d for d in devices if d.get("site_id") == site_id]
    logger.info(f"Found {len(site_devices)} devices registered for site {site_id}")
    
    for device in site_devices:
        device_type = device.get("type")
        hostname = device.get("hostname")
        try:
            if device_type == "cisco_aci":
                audit_cisco_aci(device, site_id)
            elif device_type == "cisco_nexus":
                audit_cisco_nexus(device, site_id)
            elif device_type == "palo_alto":
                audit_palo_alto(device, site_id)
            elif device_type == "f5_bigip":
                audit_f5(device, site_id)
            elif device_type == "cisco_ios_switch":
                audit_cisco_ios_switch(device, site_id)
            elif device_type == "cisco_ios_router":
                audit_cisco_ios_router(device, site_id)
            else:
                logger.warning(f"Unsupported device type '{device_type}' for {hostname}. Skipping.")
        except Exception as e:
            logger.error(f"Error executing agent audit on {hostname}: {e}", exc_info=True)

    # 3. Run Orchestrator Audit
    try:
        run_orchestrator(site_id, config)
    except Exception as e:
        logger.error(f"Orchestrator failed for site {site_id}: {e}", exc_info=True)

    logger.info(f"========== Audit Cycle Completed for Site: {site_id} ==========\n")

def main():
    parser = argparse.ArgumentParser(description="AINO Audit Runtime")
    parser.add_argument("--inventory", default="inventory.json", help="Path to inventory.json")
    parser.add_argument("--config", default="params.json", help="Path to params.json (LLM config)")
    parser.add_argument("--interval", type=int, default=0, help="Background polling interval (seconds)")
    args = parser.parse_args()

    logger.info("Initializing AINO Database")
    init_db()

    # Load parameters
    if os.path.exists(args.config):
        with open(args.config, 'r') as f:
            config = json.load(f)
    else:
        config = {}

    while True:
        # Load registry/inventory dynamically in case it gets updated
        if not os.path.exists(args.inventory):
            logger.error(f"Inventory file not found at {args.inventory}")
            if args.interval > 0:
                time.sleep(args.interval)
                continue
            else:
                return

        with open(args.inventory, 'r') as f:
            inventory = json.load(f)

        sites = inventory.get("sites", {})
        devices = inventory.get("devices", [])
        common_folders = inventory.get("common_sharepoint_folders", [])

        for site_id, site_info in sites.items():
            try:
                run_site_audit_cycle(site_id, site_info, devices, common_folders, config)
            except Exception as e:
                logger.error(f"Critical failure in audit cycle for site {site_id}: {e}")

        if args.interval > 0:
            logger.info(f"Awaiting {args.interval} seconds for the next audit cycle...")
            time.sleep(args.interval)
        else:
            logger.info("One-shot audit cycle complete.")
            break

if __name__ == "__main__":
    main()
