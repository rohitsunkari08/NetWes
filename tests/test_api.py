import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from datetime import datetime, timezone

from main import app
from database import engine, Base, SessionLocal
import models
from ttl_worker import run_ttl_cleanup
import orchestrator

# Ensure tables are created
Base.metadata.create_all(bind=engine)

client = TestClient(app)

# Helper to get a clean DB session
@pytest.fixture(scope="function")
def db():
    db_session = SessionLocal()
    try:
        # Clean up tables before each test
        for table in reversed(Base.metadata.sorted_tables):
            db_session.execute(table.delete())
        db_session.commit()
        yield db_session
    finally:
        db_session.close()

def test_google_login(db: Session):
    response = client.post("/api/auth/google", json={"token": "mock_token"})
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    
    # Verify user was created in DB
    user = db.query(models.User).first()
    assert user is not None
    assert user.email == "demo@example.com"

@pytest.fixture
def auth_token():
    response = client.post("/api/auth/google", json={"token": "mock_token"})
    return response.json()["access_token"]

def test_create_and_list_chats(db: Session, auth_token: str):
    headers = {"Authorization": f"Bearer {auth_token}"}
    
    # Create chat
    create_resp = client.post("/api/chats", json={"title": "Test Chat", "mode": "design", "dialect": "postgres"}, headers=headers)
    assert create_resp.status_code == 200
    chat_data = create_resp.json()
    assert chat_data["title"] == "Test Chat"
    assert chat_data["status"] == "active"
    
    # List chats
    list_resp = client.get("/api/chats", headers=headers)
    assert list_resp.status_code == 200
    chats = list_resp.json()
    assert len(chats) == 1
    assert chats[0]["id"] == chat_data["id"]
    
    # Verify schema state was initialized
    schema_state = db.query(models.SchemaState).filter(models.SchemaState.chat_id == chat_data["id"]).first()
    assert schema_state is not None
    assert schema_state.version == 1
    assert schema_state.tables_json == []

# Mock the orchestrator LLM call for testing
async def mock_process_user_intent(user_input, current_schema, **kwargs):
    return {
        "intent": "schema_design",
        "explanation": "I created a users table.",
        "sql": "CREATE TABLE users (id SERIAL PRIMARY KEY);",
        "updated_schema_json": [{"name": "users", "columns": [{"name": "id", "type": "integer"}]}]
    }

def test_send_message_and_schema_update(monkeypatch, db: Session, auth_token: str):
    # Patch the orchestrator imported in main
    monkeypatch.setattr("main.process_user_intent", mock_process_user_intent)
    
    headers = {"Authorization": f"Bearer {auth_token}"}
    create_resp = client.post("/api/chats", json={"title": "Test Chat 2"}, headers=headers)
    chat_id = create_resp.json()["id"]
    
    # Send message
    msg_resp = client.post(f"/api/chats/{chat_id}/messages", json={"content": "Create users table"}, headers=headers)
    assert msg_resp.status_code == 200
    msg_data = msg_resp.json()
    
    assert "users table" in msg_data["message"]
    assert "CREATE TABLE" in msg_data["sql"]
    assert msg_data["schema_version"] == 2
    
    # Verify DB artifacts
    schema_state = db.query(models.SchemaState).filter(models.SchemaState.chat_id == chat_id).first()
    assert schema_state.version == 2
    assert len(schema_state.tables_json) == 1
    assert schema_state.tables_json[0]["name"] == "users"

    artifact = db.query(models.GeneratedArtifact).filter(models.GeneratedArtifact.chat_id == chat_id).first()
    assert artifact is not None
    assert artifact.sql_type == "schema_design"
    assert "CREATE TABLE users" in artifact.sql_text

def test_ttl_cleanup(db: Session, auth_token: str):
    headers = {"Authorization": f"Bearer {auth_token}"}
    create_resp = client.post("/api/chats", json={"title": "Expired Chat"}, headers=headers)
    chat_id = create_resp.json()["id"]
    
    # Manually backdate expires_at in DB
    chat = db.query(models.Chat).filter(models.Chat.id == chat_id).first()
    chat.expires_at = datetime(2000, 1, 1, tzinfo=timezone.utc)
    db.commit()
    
    # Run TTL worker
    cleaned_count = run_ttl_cleanup(db)
    assert cleaned_count == 1
    
    # Verify status updated
    db.refresh(chat)
    assert chat.status == models.ChatStatus.ARCHIVED
    
    # Verify it doesn't show in list
    list_resp = client.get("/api/chats", headers=headers)
    assert len(list_resp.json()) == 0
