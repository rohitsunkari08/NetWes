import pytest
from sqlalchemy.orm import Session
from datetime import datetime, timezone
from database import engine, Base, SessionLocal
from introspection import introspect_db_schema
from rag_pipeline import embed_and_store_schema, retrieve_relevant_schema_context
import models
import rag_pipeline

# Ensure all new tables are created
Base.metadata.create_all(bind=engine)

@pytest.fixture(scope="function")
def db():
    db_session = SessionLocal()
    try:
        yield db_session
    finally:
        db_session.close()

def test_introspect_db_schema():
    # Introspect our own PostgreSQL database
    db_uri = "postgresql://nl2sql_user:nl2sql_password@localhost:5432/nl2sql_db"
    
    tables_json = introspect_db_schema(db_uri)
    
    assert isinstance(tables_json, list)
    assert len(tables_json) > 0
    
    # Verify 'users' table was correctly introspected
    users_table = next((t for t in tables_json if t["name"] == "users"), None)
    assert users_table is not None
    assert "email" in [c["name"] for c in users_table["columns"]]
    assert "id" in users_table["primary_key"]

def test_rag_pipeline(monkeypatch, db: Session):
    # Mock Gemini embedding to return a dummy 768-dimensional vector
    def mock_get_embedding(text):
        return [0.1] * 768  
        
    monkeypatch.setattr(rag_pipeline, "get_embedding", mock_get_embedding)
    
    chat_id = 9999
    
    # Setup dummy user and chat
    user = models.User(id=9999, email="rag@example.com")
    db.add(user)
    db.commit()
    
    chat = models.Chat(id=chat_id, user_id=9999, title="RAG Chat", mode="connect", expires_at=datetime(2099, 1, 1, tzinfo=timezone.utc))
    db.add(chat)
    db.commit()
    
    tables_json = [
        {"name": "test_table", "columns": [{"name": "id", "type": "INTEGER"}]}
    ]
    
    # Test generation and storage of embeddings
    embed_and_store_schema(db, chat_id, tables_json)
    
    # Verify it was stored in DB
    count = db.query(models.SchemaEmbedding).filter(models.SchemaEmbedding.chat_id == chat_id).count()
    assert count == 1
    
    # Test retrieval via pgvector semantic search
    context = retrieve_relevant_schema_context(db, chat_id, "find id")
    assert "test_table" in context
    
    # Cleanup
    db.query(models.SchemaEmbedding).filter(models.SchemaEmbedding.chat_id == chat_id).delete()
    db.query(models.Chat).filter(models.Chat.id == chat_id).delete()
    db.query(models.User).filter(models.User.id == 9999).delete()
    db.commit()
