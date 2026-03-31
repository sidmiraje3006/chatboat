# src/core/vector_store.py
import os
from typing import Any

from pydantic import BaseModel, Field

from src.config.settings import config

# Initialize ChromaDB 
CHROMA_PATH = "data/chroma_db"
chroma_client = None

try:
    import chromadb
    os.makedirs(CHROMA_PATH, exist_ok=True)
    chroma_client = chromadb.PersistentClient(path=CHROMA_PATH)
    print("[VectorStore] ChromaDB initialized successfully")
except ImportError as e:
    print(f"[VectorStore] WARNING: ChromaDB not available: {e}")
except Exception as e:
    print(f"[VectorStore] WARNING: Failed to initialize ChromaDB: {e}")


class RerankDecision(BaseModel):
    """Schema for LLM reranking decision."""
    best_table_match: str = Field(
        description="The exact name of the best matching target table. Output 'No Match' if none apply."
    )
    confidence_reasoning: str = Field(
        description="A 1-sentence explanation of why this target table is the best semantic match."
    )


def safe_create_engine(uri: str):
    """Safely create a database engine."""
    try:
        from sqlalchemy import create_engine
        return create_engine(uri), None
    except Exception as e:
        return None, f"Failed to create engine: {str(e)}"


def safe_dispose_engine(engine) -> None:
    """Safely dispose of database engine."""
    if engine:
        try:
            engine.dispose()
        except Exception:
            pass


def safe_get_llm():
    """Safely initialize the Anthropic LLM for reranking."""
    try:
        from langchain_anthropic import ChatAnthropic
        
        if not config.ANTHROPIC_API_KEY:
            return None, "ANTHROPIC_API_KEY not configured"
        
        llm_kwargs = {
            "api_key": config.ANTHROPIC_API_KEY,
            "model": "claude-opus-4-5",
            "temperature": 0,
            "max_tokens": 1000
        }
        
        if config.ANTHROPIC_API_BASE:
            llm_kwargs["base_url"] = config.ANTHROPIC_API_BASE
        
        llm = ChatAnthropic(**llm_kwargs)
        return llm, None
        
    except Exception as e:
        return None, f"Failed to initialize LLM: {str(e)}"


def build_target_vector_catalog(target_uri: str) -> tuple[bool, str | None]:
    """
    Reads the target database and builds a vector catalog of all tables.
    Returns (success, error_message).
    """
    print(f"[VectorStore] Building Vector Catalog for: {target_uri[:50]}...")
    
    if not chroma_client:
        return False, "ChromaDB not available"
    
    engine = None
    
    try:
        from sqlalchemy import inspect
        
        # Connect to database
        engine, engine_error = safe_create_engine(target_uri)
        if engine_error:
            return False, engine_error
        
        inspector = inspect(engine)
        
        # Delete existing collection if it exists
        try:
            chroma_client.delete_collection("target_tables")
        except Exception:
            pass
        
        # Create new collection
        try:
            collection = chroma_client.create_collection("target_tables")
        except Exception as e:
            return False, f"Failed to create collection: {str(e)}"
        
        # Build documents
        documents = []
        metadatas = []
        ids = []
        
        try:
            table_names = inspector.get_table_names()
        except Exception as e:
            return False, f"Failed to get table names: {str(e)}"
        
        for table_name in table_names:
            try:
                columns = inspector.get_columns(table_name)
                col_details = [f"{col['name']} ({col['type']})" for col in columns]
                doc_text = f"Target Table: {table_name} | Columns: {', '.join(col_details)}"
                
                documents.append(doc_text)
                metadatas.append({"table_name": table_name})
                ids.append(table_name)
            except Exception as e:
                print(f"    [WARNING] Failed to process table {table_name}: {e}")
                continue
        
        if documents:
            try:
                collection.add(documents=documents, metadatas=metadatas, ids=ids)
                print(f"[VectorStore] Catalog built: {len(ids)} tables embedded")
                return True, None
            except Exception as e:
                return False, f"Failed to add documents to collection: {str(e)}"
        else:
            return False, "No tables found in target database"
            
    except Exception as e:
        return False, f"Unexpected error: {str(e)}"
    finally:
        safe_dispose_engine(engine)


def find_best_target_match(source_table_name: str, source_schema_text: str) -> str:
    """
    Searches the Vector Catalog for Top 3 matches, 
    then uses an LLM to pick the absolute best.
    Returns the best matching table name or 'No Match'.
    """
    print(f"    [VectorStore] Finding match for: {source_table_name}")
    
    if not chroma_client:
        print("    [WARNING] ChromaDB not available, returning 'No Match'")
        return "No Match"
    
    try:
        # Get collection
        try:
            collection = chroma_client.get_collection("target_tables")
        except Exception as e:
            print(f"    [WARNING] Collection not found: {e}")
            return "No Match"
        
        # Query for top 3 matches
        query_text = f"Source Table: {source_table_name} | Columns: {source_schema_text}"
        
        try:
            results = collection.query(query_texts=[query_text], n_results=3)
        except Exception as e:
            print(f"    [WARNING] Vector query failed: {e}")
            return "No Match"
        
        if not results.get('metadatas') or not results['metadatas'][0]:
            print("    [WARNING] No vector matches found")
            return "No Match"
        
        # Build candidates list
        candidates = []
        for i in range(len(results['metadatas'][0])):
            try:
                target_name = results['metadatas'][0][i]['table_name']
                target_schema = results['documents'][0][i]
                candidates.append(f"OPTION {i+1} - {target_name}: {target_schema}")
            except (KeyError, IndexError) as e:
                continue
        
        if not candidates:
            return "No Match"
        
        candidates_text = "\n".join(candidates)
        
        # Use LLM to rerank
        llm, llm_error = safe_get_llm()
        if llm_error:
            print(f"    [WARNING] LLM not available for reranking: {llm_error}")
            # Fallback to first vector match
            return results['metadatas'][0][0]['table_name']
        
        try:
            from langchain_core.prompts import ChatPromptTemplate
            
            prompt = ChatPromptTemplate.from_messages([
                ("system", """You are a Principal Enterprise Data Architect. 
                I have a legacy source table and 3 potential modern target tables retrieved from a vector database.
                Your job is to evaluate the semantic meaning of the source columns against the 3 options and pick the single best target table.
                Output ONLY the JSON schema requested."""),
                ("user", """
                --- LEGACY SOURCE TABLE ---
                Table Name: {source_table}
                Columns: {source_schema}
                
                --- TOP 3 CANDIDATE TARGET TABLES ---
                {candidates}
                """)
            ])
            
            reranker_chain = prompt | llm.with_structured_output(RerankDecision)
            
            decision = reranker_chain.invoke({
                "source_table": source_table_name,
                "source_schema": source_schema_text,
                "candidates": candidates_text
            })
            
            print(f"      [Supervisor] Chose '{decision.best_table_match}' because: {decision.confidence_reasoning}")
            return decision.best_table_match
            
        except Exception as e:
            print(f"      [WARNING] Reranker failed, using vector match: {e}")
            return results['metadatas'][0][0]['table_name']
            
    except Exception as e:
        print(f"    [ERROR] Vector search failed: {e}")
        return "No Match"