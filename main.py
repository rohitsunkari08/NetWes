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

# Create DB tables
Base.metadata.create_all(bind=engine)

app = FastAPI(title="NL2SQL Platform")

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
    
    # Run Orchestrator LLM
    result = await process_user_intent(message_in.content, schema_state.tables_json)
    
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
