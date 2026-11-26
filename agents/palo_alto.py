import os
import json
import logging
from database import get_db
from models import DBDeviceState

logger = logging.getLogger("AINO_PaloAltoAgent")

def audit_palo_alto(device_info: dict, site_id: str):
    hostname = device_info["hostname"]
    ip = device_info.get("ip_address", "N/A")
    logger.info(f"Auditing Palo Alto Firewall: {hostname} ({ip})")

    # Offline/Mock parsing
    mock_file = f"mock_data/{site_id}/{hostname}_state.json"
    fw_state = {}
    
    if os.path.exists(mock_file):
        try:
            with open(mock_file, "r") as f:
                fw_state = json.load(f)
            logger.info(f"Successfully loaded operational state from mock repository for {hostname}.")
        except Exception as e:
            logger.error(f"Error parsing mock Palo Alto file for {hostname}: {e}")
    else:
        logger.warning(f"No mock config found at {mock_file}. Registering empty firewall state.")
        fw_state = {
            "security_rules": [],
            "os_version": "10.1.6"
        }

    db = next(get_db())
    
    # Save PA Security Rules
    existing_rules = db.query(DBDeviceState).filter_by(
        site_id=site_id, hostname=hostname, parameter_key="palo_alto_rules"
    ).first()
    
    rules_value = json.dumps(fw_state.get("security_rules", []))
    if existing_rules:
        existing_rules.parameter_value = rules_value
    else:
        db.add(DBDeviceState(
            site_id=site_id,
            hostname=hostname,
            device_type="palo_alto",
            parameter_key="palo_alto_rules",
            parameter_value=rules_value
        ))

    # Save PA OS version
    existing_version = db.query(DBDeviceState).filter_by(
        site_id=site_id, hostname=hostname, parameter_key="device_version"
    ).first()
    
    version_value = json.dumps({"os_version": fw_state.get("os_version", "10.1.6")})
    if existing_version:
        existing_version.parameter_value = version_value
    else:
        db.add(DBDeviceState(
            site_id=site_id,
            hostname=hostname,
            device_type="palo_alto",
            parameter_key="device_version",
            parameter_value=version_value
        ))

    db.commit()
    logger.info(f"Palo Alto Firewall operational state updated in database for {hostname}.")
