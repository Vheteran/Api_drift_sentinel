import uuid
from sqlalchemy import (
    Column,
    Text,
    SmallInteger,
    Boolean,
    DateTime,
    JSON,
    Integer,
    ForeignKey,
    Uuid,
    func,
)
from sqlalchemy.orm import relationship

from .db import Base


class MonitoredEndpoint(Base):
    __tablename__ = "monitored_endpoints"
    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(Text, nullable=False)
    url = Column(Text, nullable=False)
    method = Column(Text, nullable=False, default="GET")
    headers_json = Column(JSON, nullable=False, default={"accept": "application/json"})
    auth_credential = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    last_checked_at = Column(DateTime(timezone=True), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    responses = relationship(
        "ApiResponse", back_populates="endpoint", cascade="all, delete-orphan"
    )
    drift_events = relationship(
        "DriftEvent", back_populates="endpoint", cascade="all, delete-orphan"
    )


class ApiResponse(Base):
    __tablename__ = "api_responses"
    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    endpoint_id = Column(
        Uuid(as_uuid=True),
        ForeignKey("monitored_endpoints.id", ondelete="CASCADE"),
        nullable=False,
    )
    checked_at = Column(DateTime(timezone=True), server_default=func.now())
    status_code = Column(SmallInteger, nullable=False)
    response_json = Column(JSON, nullable=False)
    schema_version = Column(Integer, nullable=False, default=1)
    request_duration_ms = Column(Integer, nullable=False, default=0)
    endpoint = relationship("MonitoredEndpoint", back_populates="responses")
    schemas = relationship(
        "ExtractedSchema", back_populates="response", cascade="all, delete-orphan"
    )


class ExtractedSchema(Base):
    __tablename__ = "extracted_schemas"
    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    response_id = Column(
        Uuid(as_uuid=True),
        ForeignKey("api_responses.id", ondelete="CASCADE"),
        nullable=False,
    )
    version = Column(Integer, nullable=False)
    fields_json = Column(JSON, nullable=False)
    generated_at = Column(DateTime(timezone=True), server_default=func.now())
    response = relationship("ApiResponse", back_populates="schemas")


class DriftEvent(Base):
    __tablename__ = "drift_events"
    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    endpoint_id = Column(
        Uuid(as_uuid=True),
        ForeignKey("monitored_endpoints.id", ondelete="CASCADE"),
        nullable=False,
    )
    old_schema_id = Column(
        Uuid(as_uuid=True), ForeignKey("extracted_schemas.id"), nullable=True
    )
    new_schema_id = Column(
        Uuid(as_uuid=True), ForeignKey("extracted_schemas.id"), nullable=True
    )
    checked_at = Column(DateTime(timezone=True), server_default=func.now())
    added_fields = Column(JSON, nullable=False, default=list)
    removed_fields = Column(JSON, nullable=False, default=list)
    renamed_fields = Column(JSON, nullable=False, default=list)
    type_changes = Column(JSON, nullable=False, default=list)
    nullable_changes = Column(JSON, nullable=False, default=list)
    risk_level = Column(Text, nullable=False)
    summary_md = Column(Text, nullable=True)
    endpoint = relationship("MonitoredEndpoint", back_populates="drift_events")
    reports = relationship(
        "Report", back_populates="drift_event", cascade="all, delete-orphan"
    )


class Report(Base):
    __tablename__ = "reports"
    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    drift_event_id = Column(
        Uuid(as_uuid=True),
        ForeignKey("drift_events.id", ondelete="CASCADE"),
        nullable=False,
    )
    generated_at = Column(DateTime(timezone=True), server_default=func.now())
    markdown_content = Column(Text, nullable=False)
    html_content = Column(Text, nullable=True)
    drift_event = relationship("DriftEvent", back_populates="reports")
