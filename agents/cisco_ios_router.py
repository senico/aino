import os
import json
import logging
from database import get_db
from models import DBDeviceState

logger = logging.getLogger("AINO_CiscoIosRouterAgent")

def audit_cisco_ios_router(device_info: dict, site_id: str):
    """
    Audits a Cisco IOS-XE WAN Router.
    In production: An LLM-driven agent connects via Netmiko SSH and dynamically determines which CLI diagnostic commands to run based on real-time observations.
    In mock: Reads from mock_data/{site_id}/devices/{hostname}.json.
    """
    hostname = device_info["hostname"]
    ip = device_info.get("ip_address", "N/A")
    logger.info(f"Auditing Cisco IOS-XE Router: {hostname} ({ip})")
    
    mock_file = f"mock_data/{site_id}/devices/{hostname}.json"
    if not os.path.exists(mock_file):
        logger.warning(f"Mock configuration file not found for {hostname} at {mock_file}. Skipping.")
        return []

    try:
        with open(mock_file, "r") as f:
            state_data = json.load(f)
            
        db = next(get_db())
        # Clear old state for this device
        db.query(DBDeviceState).filter_by(hostname=hostname).delete()
        
        # Persist new state
        for key, value in state_data.items():
            db_state = DBDeviceState(
                hostname=hostname,
                site_id=site_id,
                device_type="cisco_ios_router",
                parameter_key=key,
                parameter_value=json.dumps(value)
            )
            db.add(db_state)
            
        db.commit()
        logger.info(f"Cisco IOS-XE Router operational state updated in database for {hostname}.")
    except Exception as e:
        logger.error(f"Failed to audit Cisco IOS-XE Router {hostname}: {e}")
