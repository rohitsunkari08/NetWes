from datetime import datetime, timezone
from sqlalchemy.orm import Session
from models import Chat, ChatStatus

def run_ttl_cleanup(db: Session):
    """
    Checks for active chats that have passed their expires_at time
    and marks them as archived.
    This can be called periodically by a background task.
    """
    now = datetime.now(timezone.utc)
    
    # Find chats that are still active but have expired
    expired_chats = db.query(Chat).filter(
        Chat.status == ChatStatus.ACTIVE,
        Chat.expires_at < now
    ).all()
    
    for chat in expired_chats:
        chat.status = ChatStatus.ARCHIVED
        
    db.commit()
    return len(expired_chats)
