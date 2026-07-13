from sqlalchemy import create_engine, inspect

def introspect_db_schema(db_uri: str) -> list:
    """
    Connects to a live Database URI and extracts its structural metadata.
    Returns the schema in the tables_json list format expected by the platform.
    """
    try:
        engine = create_engine(db_uri)
        inspector = inspect(engine)
        
        tables_json = []
        
        for table_name in inspector.get_table_names():
            columns = inspector.get_columns(table_name)
            pk_constraint = inspector.get_pk_constraint(table_name)
            fks = inspector.get_foreign_keys(table_name)
            
            # Extract basic data types and clean up objects
            table_obj = {
                "name": table_name,
                "columns": [{"name": c["name"], "type": str(c["type"])} for c in columns],
                "primary_key": pk_constraint.get("constrained_columns", []) if pk_constraint else [],
                "foreign_keys": [
                    {
                        "constrained_columns": fk["constrained_columns"],
                        "referred_table": fk["referred_table"],
                        "referred_columns": fk["referred_columns"]
                    } for fk in fks
                ]
            }
            tables_json.append(table_obj)
            
        return tables_json
    except Exception as e:
        raise ValueError(f"Failed to introspect database: {str(e)}")
