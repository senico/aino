import os
import json
import logging
from database import get_db
from models import DBDeviceState

logger = logging.getLogger("AINO_CiscoACIAgent")

def audit_cisco_aci(device_info: dict, site_id: str):
    hostname = device_info["hostname"]
    ip = device_info.get("ip_address", "N/A")
    logger.info(f"Auditing Cisco ACI Fabric controller: {hostname} ({ip})")

    # In a real environment, we would do a REST call to the APIC:
    # url = f"https://{ip}:{device_info.get('api_port', 443)}/api/class/fvFaultInst.json"
    # For demonstration/offline purposes, we read mock files from the site's SharePoint directory
    mock_file = f"mock_data/{site_id}/{hostname}_state.json"
    
    aci_state = []
    if os.path.exists(mock_file):
        try:
            with open(mock_file, "r") as f:
                aci_state = json.load(f)
            logger.info(f"Successfully loaded operational state from mock repository for {hostname}.")
        except Exception as e:
            logger.error(f"Error parsing mock ACI file for {hostname}: {e}")
    else:
        logger.warning(f"No mock config found at {mock_file}. Registering empty fabric state.")
        # Default fallback structure
        aci_state = {
            "faults": [],
            "tenants": []
        }

    # Persist in DBDeviceState
    db = next(get_db())
    
    # Save ACI faults
    existing_faults = db.query(DBDeviceState).filter_by(
        site_id=site_id, hostname=hostname, parameter_key="aci_faults"
    ).first()
    
    faults_value = json.dumps(aci_state.get("faults", []))
    if existing_faults:
        existing_faults.parameter_value = faults_value
    else:
        db.add(DBDeviceState(
            site_id=site_id,
            hostname=hostname,
            device_type="cisco_aci",
            parameter_key="aci_faults",
            parameter_value=faults_value
        ))

    # Save running firmware version for bug/CVE correlation
    existing_version = db.query(DBDeviceState).filter_by(
        site_id=site_id, hostname=hostname, parameter_key="device_version"
    ).first()
    
    version_value = json.dumps({"os_version": aci_state.get("os_version", "5.2(7f)")})
    if existing_version:
        existing_version.parameter_value = version_value
    else:
        db.add(DBDeviceState(
            site_id=site_id,
            hostname=hostname,
            device_type="cisco_aci",
            parameter_key="device_version",
            parameter_value=version_value
        ))

    db.commit()
    logger.info(f"ACI Fabric operational index updated in database for {hostname}.")
