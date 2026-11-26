from datetime import date
from typing import Optional, List
from sqlalchemy import Column, Integer, String, Date, Float
from sqlalchemy.orm import declarative_base
from pydantic import BaseModel, Field

Base = declarative_base()

# --- SQLAlchemy Models (Golden Source of Truth) ---

class DBDeviceState(Base):
    __tablename__ = 'device_state'
    id = Column(Integer, primary_key=True, autoincrement=True)
    site_id = Column(String, nullable=False, index=True)
    hostname = Column(String, nullable=False, index=True)
    device_type = Column(String, nullable=False)
    parameter_key = Column(String, nullable=False, index=True) # e.g. "interface_errors", "ospf_neighbor", "f5_pool"
    parameter_value = Column(String, nullable=False) # JSON serialized data

class DBFileChecksum(Base):
    __tablename__ = 'file_checksums'
    file_path = Column(String, primary_key=True)
    site_id = Column(String, nullable=False, index=True)
    checksum = Column(String, nullable=False)
    last_ingested = Column(Date, nullable=False)

class DBAuditFinding(Base):
    __tablename__ = 'audit_findings'
    id = Column(Integer, primary_key=True, autoincrement=True)
    site_id = Column(String, nullable=False, index=True)
    hostname = Column(String, nullable=True, index=True)
    issue_type = Column(String, nullable=False) 
    description = Column(String, nullable=False)
    severity = Column(String, nullable=False)
    acknowledged = Column(Integer, default=0, nullable=False)

class DBServicenowRecord(Base):
    __tablename__ = 'servicenow_records'
    id = Column(Integer, primary_key=True, autoincrement=True)
    site_id = Column(String, nullable=False, index=True)
    record_type = Column(String, nullable=False) # e.g. "CHANGE", "RITM"
    number = Column(String, nullable=False, unique=True, index=True) # e.g. "CHG00123"
    short_description = Column(String, nullable=False)
    status = Column(String, nullable=False) # e.g. "Approved", "Implemented", "Active"
    device_hostname = Column(String, nullable=True, index=True)
    assigned_to = Column(String, nullable=True)
    summary_notes = Column(String, nullable=True)


# --- Pydantic Schemas for AI Agents (Structured Outputs) ---

class AuditIssue(BaseModel):
    hostname: Optional[str] = Field(description="Name of the audited device, or null if global to site")
    issue_type: str = Field(description="Type of the issue, e.g., 'CONFIGURATION_DRIFT', 'PHYSICAL_ERROR', 'SECURITY_VIOLATION', 'BUG_ADVISORY', 'ACI_FAULT'")
    description: str = Field(description="Detailed explanation of findings, discrepancies, or recommended actions")
    severity: str = Field(description="Severity: 'CRITICAL', 'HIGH', 'MEDIUM', 'LOW'")

class AuditReport(BaseModel):
    findings: List[AuditIssue]
