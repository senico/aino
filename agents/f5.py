import os
import json
import logging
from database import get_db
from models import DBDeviceState

logger = logging.getLogger("AINO_F5Agent")

def audit_f5(device_info: dict, site_id: str):
    hostname = device_info["hostname"]
    ip = device_info.get("ip_address", "N/A")
    logger.info(f"Auditing F5 BIG-IP Load Balancer: {hostname} ({ip})")

    # Offline/Mock parsing
    mock_file = f"mock_data/{site_id}/{hostname}_state.json"
    lb_state = {}
    
    if os.path.exists(mock_file):
        try:
            with open(mock_file, "r") as f:
                lb_state = json.load(f)
            logger.info(f"Successfully loaded operational state from mock repository for {hostname}.")
        except Exception as e:
            logger.error(f"Error parsing mock F5 file for {hostname}: {e}")
    else:
        logger.warning(f"No mock config found at {mock_file}. Registering empty load balancer state.")
        lb_state = {
            "pools": {},
            "ssl_certs": {},
            "os_version": "15.1.5"
        }

    db = next(get_db())
    
    # Save F5 Pools & Certs
    existing_pools = db.query(DBDeviceState).filter_by(
        site_id=site_id, hostname=hostname, parameter_key="f5_pools"
    ).first()
    
    pools_data = {
        "pools": lb_state.get("pools", {}),
        "ssl_certs": lb_state.get("ssl_certs", {})
    }
    pools_value = json.dumps(pools_data)
    if existing_pools:
        existing_pools.parameter_value = pools_value
    else:
        db.add(DBDeviceState(
            site_id=site_id,
            hostname=hostname,
            device_type="f5_bigip",
            parameter_key="f5_pools",
            parameter_value=pools_value
        ))

    # Save F5 OS version
    existing_version = db.query(DBDeviceState).filter_by(
        site_id=site_id, hostname=hostname, parameter_key="device_version"
    ).first()
    
    version_value = json.dumps({"os_version": lb_state.get("os_version", "15.1.5")})
    if existing_version:
        existing_version.parameter_value = version_value
    else:
        db.add(DBDeviceState(
            site_id=site_id,
            hostname=hostname,
            device_type="f5_bigip",
            parameter_key="device_version",
            parameter_value=version_value
        ))

    db.commit()
    logger.info(f"F5 BIG-IP operational state updated in database for {hostname}.")
