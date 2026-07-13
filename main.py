import os
from dotenv import load_dotenv
load_dotenv()

from datetime import datetime, timedelta, timezone
from fastapi import FastAPI, Depends, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from database import engine, Base, get_db
import models
import schemas
import auth
from orchestrator import process_user_intent
from ttl_worker import run_ttl_cleanup
from rag_pipeline import embed_and_store_schema, retrieve_relevant_schema_context
from introspection import introspect_db_schema

# Create DB tables
Base.metadata.create_all(bind=engine)

app = FastAPI(title="NL2SQL Platform")

@app.get("/")
def read_root():
    return {"status": "healthy", "service": "NetWes NL2SQL API Backend", "docs": "/docs"}

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.post("/api/auth/google", response_model=schemas.Token)
async def login_google(request: schemas.GoogleAuthRequest, db: Session = Depends(get_db)):
    # In a real app, verify_google_token would be used here.
    # For MVP, we'll mock the verification.
    user_email = "demo@example.com"
    
    user = db.query(models.User).filter(models.User.email == user_email).first()
    if not user:
        user = models.User(email=user_email, name="Demo User")
        db.add(user)
        db.commit()
        db.refresh(user)
        
    access_token = auth.create_access_token(data={"sub": user.email})
    return {"access_token": access_token, "token_type": "bearer"}

@app.get("/api/chats", response_model=list[schemas.ChatResponse])
def get_chats(db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    return db.query(models.Chat).filter(
        models.Chat.user_id == current_user.id,
        models.Chat.status == models.ChatStatus.ACTIVE
    ).order_by(models.Chat.last_visited_at.desc()).all()

@app.post("/api/chats", response_model=schemas.ChatResponse)
def create_chat(chat_in: schemas.ChatCreate, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=6)
    
    new_chat = models.Chat(
        user_id=current_user.id,
        title=chat_in.title,
        mode=chat_in.mode,
        dialect=chat_in.dialect,
        created_at=now,
        last_visited_at=now,
        expires_at=expires_at,
        status=models.ChatStatus.ACTIVE
    )
    db.add(new_chat)
    db.commit()
    db.refresh(new_chat)
    
    # Initialize empty schema state
    new_schema = models.SchemaState(chat_id=new_chat.id, version=1, tables_json=[])
    db.add(new_schema)
    db.commit()
    
    return new_chat

@app.post("/api/chats/{chat_id}/connections", response_model=schemas.ConnectionResponse)
async def create_connection(
    chat_id: int, 
    conn_in: schemas.ConnectionCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    chat = db.query(models.Chat).filter(models.Chat.id == chat_id, models.Chat.user_id == current_user.id).first()
    if not chat or chat.mode != models.ChatMode.CONNECT:
        raise HTTPException(status_code=400, detail="Invalid chat or not in connect mode")
        
    connection = models.Connection(
        chat_id=chat.id,
        source_type=conn_in.source_type,
        raw_ddl=conn_in.raw_ddl,
        encrypted_credentials=conn_in.encrypted_credentials,
        introspected_at=datetime.now(timezone.utc)
    )
    db.add(connection)
    
    tables_json = []
    if conn_in.source_type == models.ConnectionSourceType.LIVE_READONLY:
        try:
            tables_json = introspect_db_schema(conn_in.encrypted_credentials)
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e))
            
    schema_state = db.query(models.SchemaState).filter(models.SchemaState.chat_id == chat.id).first()
    schema_state.tables_json = tables_json
    db.commit()
    db.refresh(connection)
    
    background_tasks.add_task(embed_and_store_schema, db, chat.id, tables_json)
    
    return connection

@app.get("/api/chats/{chat_id}", response_model=schemas.ChatResponse)
def get_chat(chat_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    chat = db.query(models.Chat).filter(models.Chat.id == chat_id, models.Chat.user_id == current_user.id).first()
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    return chat

@app.get("/api/chats/{chat_id}/messages", response_model=list[schemas.MessageResponse])
def get_chat_messages(chat_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    chat = db.query(models.Chat).filter(models.Chat.id == chat_id, models.Chat.user_id == current_user.id).first()
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    return db.query(models.Message).filter(models.Message.chat_id == chat.id).order_by(models.Message.created_at.asc()).all()

@app.post("/api/chats/{chat_id}/messages")
async def send_message(
    chat_id: int, 
    message_in: schemas.MessageCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db), 
    current_user: models.User = Depends(auth.get_current_user)
):
    chat = db.query(models.Chat).filter(models.Chat.id == chat_id, models.Chat.user_id == current_user.id).first()
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
        
    # Update last_visited
    now = datetime.now(timezone.utc)
    chat.last_visited_at = now
    chat.expires_at = now + timedelta(days=6)
    
    # Save user message
    user_msg = models.Message(chat_id=chat.id, role=models.MessageRole.USER, content=message_in.content)
    db.add(user_msg)
    db.commit()

    # Get current schema
    schema_state = db.query(models.SchemaState).filter(models.SchemaState.chat_id == chat.id).first()
    
    # Retrieve RAG context if in Connect Mode
    rag_context = ""
    if chat.mode == models.ChatMode.CONNECT:
        rag_context = retrieve_relevant_schema_context(db, chat.id, message_in.content)

    # Run Orchestrator LLM
    result = await process_user_intent(
        user_input=message_in.content, 
        current_schema=schema_state.tables_json, 
        mode=chat.mode,
        rag_context=rag_context
    )
    
    # Save assistant message
    ai_msg = models.Message(chat_id=chat.id, role=models.MessageRole.ASSISTANT, content=result.get("explanation", ""))
    db.add(ai_msg)
    
    # If schema changed, update schema_state
    if result.get("intent") == "schema_design" and result.get("updated_schema_json"):
        schema_state.tables_json = result["updated_schema_json"]
        schema_state.version += 1
        
    # Save SQL Artifact
    if result.get("sql"):
        artifact = models.GeneratedArtifact(
            chat_id=chat.id,
            message_id=ai_msg.id,
            sql_type=result.get("intent", "query"),
            sql_text=result.get("sql"),
            dialect=chat.dialect
        )
        db.add(artifact)

    db.commit()
    
    # Trigger TTL cleanup in background
    background_tasks.add_task(run_ttl_cleanup, db)
    
    return {
        "message": ai_msg.content,
        "sql": result.get("sql", ""),
        "schema_version": schema_state.version
    }

import sqlite3

@app.post("/api/artifacts/{artifact_id}/run-demo")
def run_demo(artifact_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    artifact = db.query(models.GeneratedArtifact).filter(models.GeneratedArtifact.id == artifact_id).first()
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")
        
    chat = db.query(models.Chat).filter(models.Chat.id == artifact.chat_id, models.Chat.user_id == current_user.id).first()
    if not chat:
        raise HTTPException(status_code=403, detail="Not authorized")
        
    conn = sqlite3.connect(':memory:')
    try:
        schema_state = db.query(models.SchemaState).filter(models.SchemaState.chat_id == chat.id).first()
        cursor = conn.cursor()
        
        # Naive table creation
        for table in schema_state.tables_json:
            cols = []
            for c in table.get("columns", []):
                ctype = c.get("type", "VARCHAR").upper()
                if "INT" in ctype: ctype = "INTEGER"
                elif "CHAR" in ctype or "TEXT" in ctype: ctype = "TEXT"
                elif "DATE" in ctype or "TIME" in ctype: ctype = "TEXT"
                cols.append(f"{c['name']} {ctype}")
            create_stmt = f"CREATE TABLE IF NOT EXISTS {table['name']} ({', '.join(cols)});"
            try:
                cursor.execute(create_stmt)
            except Exception as e:
                pass
                
        cursor.execute(artifact.sql_text)
        
        if artifact.sql_text.strip().upper().startswith("SELECT") or "RETURNING" in artifact.sql_text.upper():
            columns = [description[0] for description in cursor.description] if cursor.description else []
            rows = cursor.fetchall()
            return {"columns": columns, "rows": rows}
        else:
            conn.commit()
            return {"message": "Execution successful", "columns": [], "rows": []}
            
    except Exception as e:
        return {"error": str(e)}
    finally:
        conn.close()

@app.get("/api/chats/{chat_id}/schema")
def get_schema(chat_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    chat = db.query(models.Chat).filter(models.Chat.id == chat_id, models.Chat.user_id == current_user.id).first()
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    schema_state = db.query(models.SchemaState).filter(models.SchemaState.chat_id == chat.id).first()
    return {"tables": schema_state.tables_json, "version": schema_state.version}

@app.get("/api/chats/{chat_id}/artifacts")
def get_artifacts(chat_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    chat = db.query(models.Chat).filter(models.Chat.id == chat_id, models.Chat.user_id == current_user.id).first()
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    artifacts = db.query(models.GeneratedArtifact).filter(models.GeneratedArtifact.chat_id == chat.id).all()
    # Serialize artifacts
    result = []
    for a in artifacts:
        result.append({
            "id": a.id,
            "sql_type": a.sql_type,
            "sql_text": a.sql_text,
            "dialect": a.dialect
        })
    return result

@app.delete("/api/chats/{chat_id}")
def delete_chat(chat_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    chat = db.query(models.Chat).filter(models.Chat.id == chat_id, models.Chat.user_id == current_user.id).first()
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    
    chat.status = models.ChatStatus.DELETED
    db.commit()
    
    return {"message": "Chat deleted"}
