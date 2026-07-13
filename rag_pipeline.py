import os
import google.generativeai as genai
from sqlalchemy.orm import Session
from models import SchemaEmbedding

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
genai.configure(api_key=GEMINI_API_KEY)

def get_embedding(text: str) -> list[float]:
    """Generates an embedding vector using Gemini's embedding model."""
    result = genai.embed_content(
        model="models/text-embedding-004",
        content=text
    )
    return result['embedding']

def embed_and_store_schema(db: Session, chat_id: int, tables_json: list):
    """
    Generates text representations for the given tables, computes embeddings, 
    and inserts them into the SchemaEmbedding pgvector table.
    """
    # Remove old embeddings for this chat
    db.query(SchemaEmbedding).filter(SchemaEmbedding.chat_id == chat_id).delete()
    
    for table in tables_json:
        # Create a rich text representation of the table schema
        columns_str = ", ".join([f"{c['name']} ({c['type']})" for c in table.get('columns', [])])
        text_content = f"Table {table['name']} contains columns: {columns_str}. "
        if table.get("primary_key"):
            text_content += f"Primary key: {', '.join(table['primary_key'])}. "
        
        vector = get_embedding(text_content)
        
        embed_record = SchemaEmbedding(
            chat_id=chat_id,
            source="table",
            ref_id=table["name"],
            embedding_vector=vector,
            text_content=text_content
        )
        db.add(embed_record)
        
    db.commit()

def retrieve_relevant_schema_context(db: Session, chat_id: int, user_query: str, top_k: int = 3) -> str:
    """
    Embeds the user query, performs a cosine similarity search against pgvector, 
    and returns a textual context string of the most relevant tables/columns.
    """
    # Check if there are any embeddings first
    count = db.query(SchemaEmbedding).filter(SchemaEmbedding.chat_id == chat_id).count()
    if count == 0:
        return ""

    query_vector = get_embedding(user_query)
    
    # Retrieve top K using pgvector cosine distance
    results = db.query(SchemaEmbedding).filter(
        SchemaEmbedding.chat_id == chat_id
    ).order_by(
        SchemaEmbedding.embedding_vector.cosine_distance(query_vector)
    ).limit(top_k).all()
    
    context = "Retrieved Relevant Schema Elements:\n"
    for r in results:
        context += f"- {r.text_content}\n"
        
    return context
