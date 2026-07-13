from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Enum, JSON
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
import enum
from database import Base
from pgvector.sqlalchemy import Vector

class ChatMode(str, enum.Enum):
    DESIGN = "design"
    CONNECT = "connect"

class ChatStatus(str, enum.Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"
    DELETED = "deleted"

class MessageRole(str, enum.Enum):
    USER = "user"
    ASSISTANT = "assistant"

class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    name = Column(String(255), nullable=True)
    google_id = Column(String(255), unique=True, index=True, nullable=True)
    avatar_url = Column(String(1024), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    chats = relationship("Chat", back_populates="owner")

class Chat(Base):
    __tablename__ = "chats"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(255), nullable=False)
    mode = Column(Enum(ChatMode), default=ChatMode.DESIGN, nullable=False)
    dialect = Column(String(50), default="postgres", nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    last_visited_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    expires_at = Column(DateTime, nullable=False)
    status = Column(Enum(ChatStatus), default=ChatStatus.ACTIVE, nullable=False)

    owner = relationship("User", back_populates="chats")
    messages = relationship("Message", back_populates="chat", cascade="all, delete-orphan")
    schema_state = relationship("SchemaState", back_populates="chat", uselist=False, cascade="all, delete-orphan")
    artifacts = relationship("GeneratedArtifact", back_populates="chat", cascade="all, delete-orphan")
    connection = relationship("Connection", back_populates="chat", uselist=False, cascade="all, delete-orphan")
    embeddings = relationship("SchemaEmbedding", back_populates="chat", cascade="all, delete-orphan")

class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    chat_id = Column(Integer, ForeignKey("chats.id"), nullable=False)
    role = Column(Enum(MessageRole), nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    chat = relationship("Chat", back_populates="messages")

class SchemaState(Base):
    __tablename__ = "schema_state"

    id = Column(Integer, primary_key=True, index=True)
    chat_id = Column(Integer, ForeignKey("chats.id"), nullable=False, unique=True)
    version = Column(Integer, default=1, nullable=False)
    tables_json = Column(JSON, nullable=False, default=list) # List of table definitions
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    chat = relationship("Chat", back_populates="schema_state")

class GeneratedArtifact(Base):
    __tablename__ = "generated_artifacts"

    id = Column(Integer, primary_key=True, index=True)
    chat_id = Column(Integer, ForeignKey("chats.id"), nullable=False)
    message_id = Column(Integer, ForeignKey("messages.id"), nullable=True)
    sql_type = Column(String(50), nullable=False) # ddl, dml, query
    sql_text = Column(Text, nullable=False)
    dialect = Column(String(50), nullable=False)
    
    chat = relationship("Chat", back_populates="artifacts")

class ConnectionSourceType(str, enum.Enum):
    UPLOAD_DDL = "upload_ddl"
    LIVE_READONLY = "live_readonly"

class Connection(Base):
    __tablename__ = "connections"

    id = Column(Integer, primary_key=True, index=True)
    chat_id = Column(Integer, ForeignKey("chats.id"), nullable=False, unique=True)
    source_type = Column(Enum(ConnectionSourceType), nullable=False)
    encrypted_credentials = Column(String(1024), nullable=True) # DB URI
    raw_ddl = Column(Text, nullable=True)
    introspected_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    chat = relationship("Chat", back_populates="connection")

class SchemaEmbedding(Base):
    __tablename__ = "schema_embeddings"

    id = Column(Integer, primary_key=True, index=True)
    chat_id = Column(Integer, ForeignKey("chats.id"), nullable=False)
    source = Column(String(50), nullable=False) # 'table' or 'column'
    ref_id = Column(String(255), nullable=False) # e.g. 'users', 'users.id'
    embedding_vector = Column(Vector(768)) # 768 dimensions for Gemini text-embedding-004
    text_content = Column(Text, nullable=False)

    chat = relationship("Chat", back_populates="embeddings")
