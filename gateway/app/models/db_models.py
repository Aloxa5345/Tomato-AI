from sqlalchemy import Column, String, Boolean, Integer, Numeric, BigInteger, Text, ARRAY, ForeignKey, DateTime, func
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from pgvector.sqlalchemy import Vector
import uuid
from app.database import Base


class Team(Base):
    __tablename__ = "teams"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(Text, nullable=False, unique=True)
    routing_policy = Column(Text, nullable=False, default="cheapest")
    budget_inr = Column(Numeric(14, 4))
    budget_tokens = Column(BigInteger)
    blocked_topics = Column(ARRAY(Text), default=[])
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    api_keys = relationship("ApiKey", back_populates="team", cascade="all, delete")
    usage_records = relationship("UsageRecord", back_populates="team")
    traces = relationship("Trace", back_populates="team")


class ApiKey(Base):
    __tablename__ = "api_keys"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    team_id = Column(UUID(as_uuid=True), ForeignKey("teams.id", ondelete="CASCADE"), nullable=False)
    key_hash = Column(Text, nullable=False, unique=True)
    rpm_limit = Column(Integer, default=60)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    team = relationship("Team", back_populates="api_keys")
    usage_records = relationship("UsageRecord", back_populates="api_key")


class UsageRecord(Base):
    __tablename__ = "usage_records"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    team_id = Column(UUID(as_uuid=True), ForeignKey("teams.id"), nullable=False)
    api_key_id = Column(UUID(as_uuid=True), ForeignKey("api_keys.id"), nullable=False)
    provider = Column(Text, nullable=False)
    model = Column(Text, nullable=False)
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    cost_inr = Column(Numeric(14, 6), default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    team = relationship("Team", back_populates="usage_records")
    api_key = relationship("ApiKey", back_populates="usage_records")


class Trace(Base):
    __tablename__ = "traces"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    request_id = Column(Text, nullable=False)
    team_id = Column(UUID(as_uuid=True), ForeignKey("teams.id"))
    provider = Column(Text)
    model = Column(Text)
    prompt_tokens = Column(Integer)
    completion_tokens = Column(Integer)
    cost_inr = Column(Numeric(14, 6))
    latency_ms = Column(Integer)
    cache_hit = Column(Boolean, default=False)
    fallback_used = Column(Boolean, default=False)
    routing_policy = Column(Text)
    status = Column(Text)
    error_message = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    team = relationship("Team", back_populates="traces")


class Prompt(Base):
    __tablename__ = "prompts"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(Text, nullable=False)
    version = Column(Integer, nullable=False, default=1)
    content = Column(Text, nullable=False)
    variables = Column(ARRAY(Text), default=[])
    is_active = Column(Boolean, default=False)
    team_id = Column(UUID(as_uuid=True), ForeignKey("teams.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class EvalDataset(Base):
    __tablename__ = "eval_datasets"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(Text, nullable=False)
    items = Column(JSONB, default=[])
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class EvalRun(Base):
    __tablename__ = "eval_runs"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(Text, nullable=False)
    prompt_a_id = Column(UUID(as_uuid=True), ForeignKey("prompts.id"))
    prompt_b_id = Column(UUID(as_uuid=True), ForeignKey("prompts.id"))
    model_a = Column(Text, nullable=False)
    model_b = Column(Text, nullable=False)
    dataset_id = Column(UUID(as_uuid=True), ForeignKey("eval_datasets.id"))
    status = Column(Text, default="pending")
    results = Column(JSONB)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    completed_at = Column(DateTime(timezone=True))


class CacheEmbedding(Base):
    __tablename__ = "cache_embeddings"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    team_id = Column(UUID(as_uuid=True), ForeignKey("teams.id", ondelete="CASCADE"), nullable=False)
    cache_key = Column(Text, nullable=False)
    embedding = Column(Vector(1536))
    request_hash = Column(Text, nullable=False)
    response = Column(Text, nullable=False)
    model = Column(Text, nullable=False)
    hit_count = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    expires_at = Column(DateTime(timezone=True), nullable=False)


class CircuitBreakerState(Base):
    __tablename__ = "circuit_breaker_state"
    provider = Column(Text, primary_key=True)
    state = Column(Text, default="closed")
    failure_count = Column(Integer, default=0)
    last_failure = Column(DateTime(timezone=True))
    opened_at = Column(DateTime(timezone=True))
    updated_at = Column(DateTime(timezone=True), server_default=func.now())
