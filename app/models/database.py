from sqlalchemy import Column, String, Text, DateTime, Float, Enum as SQLEnum, Index, JSON, Boolean
from sqlalchemy.orm import declarative_base
from sqlalchemy.sql import func
from app.models.schemas import ExtractionMethod, ExtractionStatus
import uuid

Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email = Column(String(255), nullable=False, unique=True, index=True)
    password_hash = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True, index=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    __table_args__ = (
        Index("ix_users_email", "email"),
        Index("ix_users_is_active", "is_active"),
    )


class JobExtraction(Base):
    __tablename__ = "job_extractions"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    source_url = Column(Text, nullable=False)
    normalized_url = Column(String(2048), nullable=False, unique=True)
    domain = Column(String(255), nullable=False, index=True)
    status = Column(SQLEnum(ExtractionStatus), default=ExtractionStatus.PENDING, nullable=False)
    extraction_method = Column(SQLEnum(ExtractionMethod), nullable=True)
    title = Column(String(500), nullable=True)
    company = Column(String(500), nullable=True)
    location = Column(String(500), nullable=True)
    employment_type = Column(String(100), nullable=True)
    salary_range = Column(String(200), nullable=True)
    description = Column(Text, nullable=True)
    responsibilities = Column(JSON, default=list)
    requirements = Column(JSON, default=list)
    benefits = Column(JSON, default=list)
    posted_date = Column(DateTime, nullable=True)
    application_deadline = Column(DateTime, nullable=True)
    remote_policy = Column(String(100), nullable=True)
    experience_level = Column(String(100), nullable=True)
    industry = Column(String(200), nullable=True)
    raw_metadata = Column(JSON, default=dict)
    raw_html = Column(Text, nullable=True)
    confidence_score = Column(Float, nullable=True)
    error_message = Column(Text, nullable=True)
    retry_count = Column(Float, default=0)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)
    completed_at = Column(DateTime, nullable=True)

    __table_args__ = (
        Index("ix_job_extractions_status", "status"),
        Index("ix_job_extractions_created_at", "created_at"),
        Index("ix_job_extractions_domain_status", "domain", "status"),
    )


class ValidJob(Base):
    __tablename__ = "valid_jobs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    source_url = Column(Text, nullable=False, unique=True)
    normalized_url = Column(String(2048), nullable=False, unique=True)
    domain = Column(String(255), nullable=False, index=True)
    title = Column(String(500), nullable=True)
    company = Column(String(500), nullable=False)
    location = Column(String(500), nullable=True)
    description = Column(Text, nullable=True)
    posted_date = Column(DateTime, nullable=True)
    experience_level = Column(String(100), nullable=True)
    industry = Column(String(200), nullable=True)
    raw_metadata = Column(JSON, default=dict)
    similarity_hash = Column(String(64), nullable=True, index=True)
    extraction_id = Column(String(36), nullable=True, index=True)
    scraped_at = Column(DateTime, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    __table_args__ = (
        Index("ix_valid_jobs_company", "company"),
        Index("ix_valid_jobs_domain_company", "domain", "company"),
        Index("ix_valid_jobs_created_at", "created_at"),
    )


class InvalidJob(Base):
    __tablename__ = "invalid_jobs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    source_url = Column(Text, nullable=False, unique=True)
    normalized_url = Column(String(2048), nullable=False, unique=True)
    domain = Column(String(255), nullable=False, index=True)
    title = Column(String(500), nullable=True)
    company = Column(String(500), nullable=False)
    location = Column(String(500), nullable=True)
    description = Column(Text, nullable=True)
    posted_date = Column(DateTime, nullable=True)
    experience_level = Column(String(100), nullable=True)
    industry = Column(String(200), nullable=True)
    raw_metadata = Column(JSON, default=dict)
    duplicate_of_job_id = Column(String(36), nullable=True, index=True)
    duplication_reason = Column(String(500), nullable=True)
    similarity_score = Column(Float, nullable=True)
    similarity_hash = Column(String(64), nullable=True, index=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    __table_args__ = (
        Index("ix_invalid_jobs_company", "company"),
        Index("ix_invalid_jobs_domain_company", "domain", "company"),
        Index("ix_invalid_jobs_duplicate_of", "duplicate_of_job_id"),
        Index("ix_invalid_jobs_created_at", "created_at"),
    )


class APIPatternRegistry(Base):
    __tablename__ = "api_pattern_registry"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    domain_pattern = Column(String(255), nullable=False, unique=True)
    api_endpoint_template = Column(Text, nullable=True)
    json_ld_selector = Column(String(255), nullable=True)
    extraction_hints = Column(JSON, default=dict)
    priority = Column(Float, default=0)
    is_active = Column(Float, default=1)
    success_rate = Column(Float, default=0.0)
    last_success_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)
