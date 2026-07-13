from pydantic import BaseModel, EmailStr
from typing import List, Optional, Dict, Any
from datetime import datetime
from models import ChatMode, ChatStatus, MessageRole, ConnectionSourceType

class Token(BaseModel):
    access_token: str
    token_type: str

class UserBase(BaseModel):
    email: EmailStr
    name: Optional[str] = None
    avatar_url: Optional[str] = None

class UserResponse(UserBase):
    id: int
    created_at: datetime
    class Config:
        from_attributes = True

class ChatCreate(BaseModel):
    title: str
    mode: ChatMode = ChatMode.DESIGN
    dialect: str = "postgres"

class ChatResponse(ChatCreate):
    id: int
    user_id: int
    created_at: datetime
    last_visited_at: datetime
    expires_at: datetime
    status: ChatStatus
    class Config:
        from_attributes = True

class MessageCreate(BaseModel):
    content: str

class MessageResponse(BaseModel):
    id: int
    chat_id: int
    role: MessageRole
    content: str
    created_at: datetime
    class Config:
        from_attributes = True

class SchemaStateResponse(BaseModel):
    id: int
    chat_id: int
    version: int
    tables_json: List[Dict[str, Any]]
    updated_at: datetime
    class Config:
        from_attributes = True

class GoogleAuthRequest(BaseModel):
    token: str # ID token from Google Sign-In

class ConnectionCreate(BaseModel):
    source_type: ConnectionSourceType
    raw_ddl: Optional[str] = None
    encrypted_credentials: Optional[str] = None # Plain DB URI for MVP

class ConnectionResponse(BaseModel):
    id: int
    chat_id: int
    source_type: ConnectionSourceType
    introspected_at: Optional[datetime] = None
    class Config:
        from_attributes = True
