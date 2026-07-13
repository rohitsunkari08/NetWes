import os
import json
import google.generativeai as genai

# Read API key from env or use a fallback for safety (though it will fail without a valid key)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
genai.configure(api_key=GEMINI_API_KEY)

model = genai.GenerativeModel('gemini-3.5-flash')

async def process_user_intent(user_input: str, current_schema: list, mode: str = "design", rag_context: str = "") -> dict:
    """
    Takes the user input and the current schema representation, and uses Gemini
    to either design new schema tables or query the existing ones.
    """
    mode_instructions = ""
    if mode == "connect":
        mode_instructions = f"""
        You are in CONNECT MODE. The user is querying a pre-existing database schema.
        DO NOT invent tables or columns. Strictly use the provided schema context.
        WARNING: If generating SQL in connect mode, refuse destructive DDL (like DROP or TRUNCATE).
        
        RAG Schema Context retrieved for this query:
        {rag_context}
        """
    else:
        mode_instructions = "You are in DESIGN MODE. You may design new tables and update the schema based on the user's request."

    prompt = f"""
    You are an AI database architect and SQL expert.
    The current database schema is described in JSON: {json.dumps(current_schema)}
    
    {mode_instructions}
    
    The user is asking: "{user_input}"
    
    Determine if the user wants to:
    1. Modify or design the schema (add tables, columns, relations). (Only valid in DESIGN MODE)
    2. Query data or insert data based on the current schema.
    
    If it's a schema modification, provide the updated full schema in JSON format, 
    and provide the PostgreSQL DDL commands to make those changes.
    
    If it's a query, provide the exact PostgreSQL SQL query to achieve their goal.
    
    Respond STRICTLY in the following JSON format:
    {{
      "intent": "schema_design" | "query",
      "explanation": "A short, user-friendly explanation of what you did",
      "sql": "The raw SQL string (DDL or query)",
      "updated_schema_json": [ array of updated table objects, if intent is schema_design, else null ]
    }}
    """
    
    try:
        response = model.generate_content(prompt)
        text = response.text
        
        # Clean up markdown code blocks if the model outputs them
        if text.startswith("```json"):
            text = text[7:-3].strip()
        elif text.startswith("```"):
            text = text[3:-3].strip()
            
        result = json.loads(text)
        return result
    except Exception as e:
        return {
            "intent": "error",
            "explanation": f"Failed to process with LLM: {str(e)}",
            "sql": "",
            "updated_schema_json": None
        }
