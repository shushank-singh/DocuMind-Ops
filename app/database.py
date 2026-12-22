import os
from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint, create_engine, text
from sqlalchemy.orm import declarative_base, deferred, relationship, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./documind.db")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class MemoryProfile(Base):
    __tablename__ = "memory_profiles"
    session_id = Column(String(64), primary_key=True)
    enabled = Column(Boolean, nullable=False)
    name = Column(String(80), nullable=False)
    preferences = Column(Text, nullable=False)
    goals = Column(Text, nullable=False)
    notes = Column(Text, nullable=False)


class MemorySettings(Base):
    """Separate table so existing profiles need no column migration."""
    __tablename__ = "memory_settings"
    session_id = Column(String(64), primary_key=True)
    learning_level = Column(String(24), nullable=False)
    programming_language = Column(String(60), nullable=False)
    answer_length = Column(String(24), nullable=False)
    recall = Column(Boolean, nullable=False)


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(64), index=True, nullable=False, default="default")
    title = Column(String(200), default="New Chat")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan")
    documents = relationship("Document", cascade="all, delete-orphan")
    pin = relationship("ChatPin", uselist=False, cascade="all, delete-orphan", lazy="joined")


class ChatPin(Base):
    __tablename__ = "chat_pins"
    conversation_id = Column(Integer, ForeignKey("conversations.id"), primary_key=True)


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("conversation_id", "digest"),)

    id = Column(Integer, primary_key=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id"), index=True, nullable=False)
    filename = Column(String(255), nullable=False)
    digest = Column(String(64), nullable=False)
    embedding_model = Column(String(128))
    chunks = relationship("DocumentChunk", cascade="all, delete-orphan")


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey("documents.id"), index=True, nullable=False)
    page = Column(Integer)
    position = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    vector = Column(LargeBinary)


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=False)
    role = Column(String(20), nullable=False)  # "user" or "assistant"
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    conversation = relationship("Conversation", back_populates="messages")
    rag_turn = relationship("RagTurn", uselist=False, cascade="all, delete-orphan")
    image = relationship("GeneratedImage", uselist=False, cascade="all, delete-orphan")
    attachment = relationship("ChatFile", uselist=False, cascade="all, delete-orphan")
    response_mode = relationship("ResponseMode", uselist=False, cascade="all, delete-orphan", lazy="joined")


class ChatFile(Base):
    __tablename__ = "chat_files"
    message_id = Column(Integer, ForeignKey("messages.id"), primary_key=True)
    name = Column(String(64), nullable=False)
    content = deferred(Column(LargeBinary, nullable=False))


class ResponseMode(Base):
    __tablename__ = "response_modes"
    message_id = Column(Integer, ForeignKey("messages.id"), primary_key=True)
    name = Column(String(24), nullable=False)


class GeneratedImage(Base):
    __tablename__ = "generated_images"
    message_id = Column(Integer, ForeignKey("messages.id"), primary_key=True)
    prompt = Column(Text, nullable=False)
    style = Column(String(32), nullable=False)
    ratio = Column(String(12), nullable=False)
    seed = Column(Integer, nullable=False)
    content = deferred(Column(LargeBinary, nullable=False))

    @property
    def url(self):
        return f"/images/{self.message_id}?v={self.seed}"


class RagTurn(Base):
    """Mark document questions so regeneration retrieves evidence again."""
    __tablename__ = "rag_turns"
    message_id = Column(Integer, ForeignKey("messages.id"), primary_key=True)


class RequestLog(Base):
    __tablename__ = "request_logs"

    id = Column(Integer, primary_key=True, index=True)
    mode = Column(String(20), nullable=False)  # "chat", "rag", or "agent"
    prompt = Column(Text, nullable=False)
    input_tokens = Column(Integer, default=0)
    output_tokens = Column(Integer, default=0)
    latency_ms = Column(Float, default=0.0)
    cached = Column(Boolean, default=False)
    owner = relationship("RequestOwner", uselist=False, cascade="all, delete-orphan")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class RequestOwner(Base):
    """New logs only. Never infer ownership of legacy prompts."""
    __tablename__ = "request_owners"
    log_id = Column(Integer, ForeignKey("request_logs.id"), primary_key=True)
    session_key = Column(String(64), nullable=False, index=True)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    if DATABASE_URL.startswith("sqlite"):
        with engine.connect() as conn:
            cols = [row[1] for row in conn.execute(text("PRAGMA table_info(conversations)")).fetchall()]
            if "session_id" not in cols:
                conn.execute(text("ALTER TABLE conversations ADD COLUMN session_id VARCHAR(64) NOT NULL DEFAULT 'default'"))
                conn.commit()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
