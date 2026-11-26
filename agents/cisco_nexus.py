import os
import json
import logging
from database import get_db
from models import DBDeviceState

logger = logging.getLogger("AINO_CiscoNexusAgent")

def audit_cisco_nexus(device_info: dict, site_id: str):
    hostname = device_info["hostname"]
    ip = device_info.get("ip_address", "N/A")
    logger.info(f"Auditing Cisco Nexus standalone switch: {hostname} ({ip})")

    # Offline/Mock parsing
    mock_file = f"mock_data/{site_id}/{hostname}_state.json"
    nexus_state = {}
    
    if os.path.exists(mock_file):
        try:
            with open(mock_file, "r") as f:
                nexus_state = json.load(f)
            logger.info(f"Successfully loaded operational state from mock repository for {hostname}.")
        except Exception as e:
            logger.error(f"Error parsing mock Nexus file for {hostname}: {e}")
    else:
        logger.warning(f"No mock config found at {mock_file}. Registering empty switch state.")
        nexus_state = {
            "interfaces": {},
            "vpc_status": "inactive",
            "os_version": "9.3(10)"
        }

    db = next(get_db())
    
    # Save Nexus interfaces counters
    existing_interfaces = db.query(DBDeviceState).filter_by(
        site_id=site_id, hostname=hostname, parameter_key="nexus_interfaces"
    ).first()
    
    interfaces_value = json.dumps(nexus_state.get("interfaces", {}))
    if existing_interfaces:
        existing_interfaces.parameter_value = interfaces_value
    else:
        db.add(DBDeviceState(
            site_id=site_id,
            hostname=hostname,
            device_type="cisco_nexus",
            parameter_key="nexus_interfaces",
            parameter_value=interfaces_value
        ))

    # Save Nexus OS version and metadata
    existing_version = db.query(DBDeviceState).filter_by(
        site_id=site_id, hostname=hostname, parameter_key="device_version"
    ).first()
    
    version_data = {
        "os_version": nexus_state.get("os_version", "9.3(10)"),
        "vpc_status": nexus_state.get("vpc_status", "inactive")
    }
    version_value = json.dumps(version_data)
    if existing_version:
        existing_version.parameter_value = version_value
    else:
        db.add(DBDeviceState(
            site_id=site_id,
            hostname=hostname,
            device_type="cisco_nexus",
            parameter_key="device_version",
            parameter_value=version_value
        ))

    db.commit()
    logger.info(f"Cisco Nexus operational state updated in database for {hostname}.")
