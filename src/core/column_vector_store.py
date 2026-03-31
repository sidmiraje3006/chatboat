# src/core/column_vector_store.py
"""
Column-level vector matching for optimized column mapping.
Uses the same pattern as table matching:
1. Build vector embeddings for target columns
2. For each source column, find top 3 candidates
3. Send only candidates to LLM for final decision
"""

import os
from typing import Optional
from pydantic import BaseModel, Field

from src.config.settings import config

# Initialize ChromaDB for column matching
CHROMA_PATH = "data/chroma_db"
chroma_client = None
embedding_function = None

try:
    import chromadb
    from chromadb.utils import embedding_functions
    
    os.makedirs(CHROMA_PATH, exist_ok=True)
    chroma_client = chromadb.PersistentClient(path=CHROMA_PATH)
    
    # Use sentence transformers for embeddings (runs locally, no API calls)
    embedding_function = embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name="all-MiniLM-L6-v2"
    )
    
    print("[ColumnVectorStore] ChromaDB initialized for column matching")
    
except ImportError as e:
    print(f"[ColumnVectorStore] WARNING: ChromaDB not available: {e}")
except Exception as e:
    print(f"[ColumnVectorStore] WARNING: Failed to initialize: {e}")


class ColumnCandidate(BaseModel):
    """A candidate target column match."""
    column_name: str
    column_type: str
    similarity_score: float = Field(ge=0.0, le=1.0)


class ColumnMatchResult(BaseModel):
    """Result of column matching for a single source column."""
    source_column: str
    source_type: str
    source_meaning: str
    candidates: list[ColumnCandidate]
    auto_matched: bool = False  # True if exact match found
    auto_match_target: Optional[str] = None


def _get_collection_name(target_table: str) -> str:
    """Generate unique collection name for a target table's columns."""
    # Sanitize table name for collection name
    safe_name = target_table.replace(".", "_").replace("-", "_").lower()
    return f"columns_{safe_name}"


def _safe_delete_collection(collection_name: str) -> None:
    """Safely delete a collection if it exists."""
    if not chroma_client:
        return
    try:
        chroma_client.delete_collection(collection_name)
    except Exception:
        pass  # Collection doesn't exist, that's fine


def build_column_vector_catalog(
    target_table: str,
    target_columns: list[dict]
) -> tuple[bool, Optional[str]]:
    """
    Build vector embeddings for all columns in a target table.
    
    Args:
        target_table: Name of the target table
        target_columns: List of column dicts with 'name' and 'type' keys
        
    Returns:
        (success, error_message)
    """
    print(f"[ColumnVectorStore] Building column catalog for: {target_table}")
    
    if not chroma_client:
        return False, "ChromaDB not available"
    
    if not target_columns:
        return False, "No target columns provided"
    
    try:
        collection_name = _get_collection_name(target_table)
        
        # Delete existing collection for this table
        _safe_delete_collection(collection_name)
        
        # Create new collection
        collection = chroma_client.create_collection(
            name=collection_name,
            embedding_function=embedding_function,
            metadata={"target_table": target_table}
        )
        
        # Build documents for each column
        documents = []
        metadatas = []
        ids = []
        
        for col in target_columns:
            col_name = col.get('name', '')
            col_type = str(col.get('type', 'UNKNOWN'))
            
            if not col_name:
                continue
            
            # Create rich text description for better semantic matching
            doc_text = f"Column: {col_name} | Type: {col_type} | Name parts: {col_name.replace('_', ' ')}"
            
            documents.append(doc_text)
            metadatas.append({
                "column_name": col_name,
                "column_type": col_type
            })
            ids.append(col_name)
        
        if not documents:
            return False, "No valid columns to index"
        
        # Add to collection (embeddings created automatically)
        collection.add(
            documents=documents,
            metadatas=metadatas,
            ids=ids
        )
        
        print(f"[ColumnVectorStore] Indexed {len(documents)} columns for {target_table}")
        return True, None
        
    except Exception as e:
        error_msg = f"Failed to build column catalog: {str(e)}"
        print(f"[ColumnVectorStore] ERROR: {error_msg}")
        return False, error_msg


def find_column_candidates(
    target_table: str,
    source_column_name: str,
    source_column_type: str,
    source_semantic_meaning: str,
    n_candidates: int = 3
) -> tuple[list[ColumnCandidate], Optional[str]]:
    """
    Find top N target column candidates for a source column using vector search.
    
    Args:
        target_table: Name of the target table
        source_column_name: Name of the source column
        source_column_type: Data type of the source column
        source_semantic_meaning: Semantic meaning from context agent
        n_candidates: Number of candidates to return (default 3)
        
    Returns:
        (list of ColumnCandidate, error_message)
    """
    if not chroma_client:
        return [], "ChromaDB not available"
    
    try:
        collection_name = _get_collection_name(target_table)
        
        # Get collection
        try:
            collection = chroma_client.get_collection(
                name=collection_name,
                embedding_function=embedding_function
            )
        except Exception as e:
            return [], f"Column collection not found for {target_table}. Run build_column_vector_catalog first."
        
        # Build query text with semantic meaning for better matching
        query_text = f"Column: {source_column_name} | Type: {source_column_type} | Meaning: {source_semantic_meaning} | Name parts: {source_column_name.replace('_', ' ')}"
        
        # Query for top N candidates
        results = collection.query(
            query_texts=[query_text],
            n_results=n_candidates,
            include=["metadatas", "distances"]
        )
        
        if not results.get('metadatas') or not results['metadatas'][0]:
            return [], None  # No matches, but not an error
        
        # Build candidate list
        candidates = []
        for i in range(len(results['metadatas'][0])):
            try:
                metadata = results['metadatas'][0][i]
                distance = results['distances'][0][i] if results.get('distances') else 0.5
                
                # Convert distance to similarity (ChromaDB returns L2 distance)
                # Lower distance = more similar, so similarity = 1 / (1 + distance)
                similarity = 1 / (1 + distance)
                
                candidates.append(ColumnCandidate(
                    column_name=metadata['column_name'],
                    column_type=metadata.get('column_type', 'UNKNOWN'),
                    similarity_score=round(similarity, 3)
                ))
            except (KeyError, IndexError) as e:
                print(f"[ColumnVectorStore] WARNING: Error processing candidate: {e}")
                continue
        
        return candidates, None
        
    except Exception as e:
        error_msg = f"Column search failed: {str(e)}"
        print(f"[ColumnVectorStore] ERROR: {error_msg}")
        return [], error_msg


def find_all_column_matches(
    target_table: str,
    target_columns: list[dict],
    source_columns: list[dict],
    n_candidates: int = 3
) -> tuple[list[ColumnMatchResult], Optional[str]]:
    """
    Find column candidates for all source columns.
    Includes auto-matching for exact/near matches.
    
    Args:
        target_table: Name of the target table
        target_columns: List of target column dicts with 'name' and 'type'
        source_columns: List of source column dicts with 'column_name', 'semantic_meaning', etc.
        n_candidates: Number of vector candidates per column
        
    Returns:
        (list of ColumnMatchResult, error_message)
    """
    print(f"[ColumnVectorStore] Finding matches for {len(source_columns)} source columns")
    
    # Step 1: Build vector catalog for target columns
    success, error = build_column_vector_catalog(target_table, target_columns)
    if not success:
        return [], error
    
    # Step 2: Create lookup for target columns (for auto-matching)
    target_lookup = {}
    for col in target_columns:
        name = col.get('name', '')
        if name:
            # Store with multiple keys for flexible matching
            target_lookup[name.lower()] = col
            target_lookup[name.lower().replace('_', '')] = col
            target_lookup[name.lower().replace('-', '')] = col
    
    # Step 3: Process each source column
    results = []
    auto_match_count = 0
    vector_match_count = 0
    
    for source_col in source_columns:
        source_name = source_col.get('column_name', '')
        source_type = source_col.get('data_type', source_col.get('inferred_domain', 'UNKNOWN'))
        source_meaning = source_col.get('semantic_meaning', '')
        
        if not source_name:
            continue
        
        # Step 3a: Try auto-matching first (exact or near-exact match)
        auto_match = _try_auto_match(source_name, target_lookup)
        
        if auto_match:
            auto_match_count += 1
            results.append(ColumnMatchResult(
                source_column=source_name,
                source_type=source_type,
                source_meaning=source_meaning,
                candidates=[],
                auto_matched=True,
                auto_match_target=auto_match['name']
            ))
            print(f"    [AUTO] {source_name} → {auto_match['name']}")
            continue
        
        # Step 3b: Use vector search for non-obvious matches
        candidates, error = find_column_candidates(
            target_table=target_table,
            source_column_name=source_name,
            source_column_type=source_type,
            source_semantic_meaning=source_meaning,
            n_candidates=n_candidates
        )
        
        if error:
            print(f"    [WARNING] Error matching {source_name}: {error}")
        
        vector_match_count += 1
        results.append(ColumnMatchResult(
            source_column=source_name,
            source_type=source_type,
            source_meaning=source_meaning,
            candidates=candidates,
            auto_matched=False,
            auto_match_target=None
        ))
        
        if candidates:
            top_candidate = candidates[0].column_name
            print(f"    [VECTOR] {source_name} → Top candidate: {top_candidate} ({candidates[0].similarity_score:.2f})")
        else:
            print(f"    [VECTOR] {source_name} → No candidates found")
    
    print(f"[ColumnVectorStore] Matching complete: {auto_match_count} auto-matched, {vector_match_count} vector-matched")
    
    return results, None


def _try_auto_match(source_name: str, target_lookup: dict) -> Optional[dict]:
    """
    Try to auto-match a source column to a target column.
    Returns the target column dict if matched, None otherwise.
    """
    source_lower = source_name.lower()
    source_normalized = source_lower.replace('_', '').replace('-', '')
    
    # Try exact match
    if source_lower in target_lookup:
        return target_lookup[source_lower]
    
    # Try normalized match (no underscores/dashes)
    if source_normalized in target_lookup:
        return target_lookup[source_normalized]
    
    # Try common variations
    variations = [
        source_lower,
        f"{source_lower}_id",
        source_lower.replace('_id', ''),
        source_lower.replace('id', '_id'),
        f"{source_lower}_name",
        source_lower.replace('_name', ''),
        f"{source_lower}_date",
        source_lower.replace('_date', ''),
        f"{source_lower}_at",
        source_lower.replace('_at', ''),
    ]
    
    for variation in variations:
        if variation in target_lookup:
            return target_lookup[variation]
        normalized = variation.replace('_', '').replace('-', '')
        if normalized in target_lookup:
            return target_lookup[normalized]
    
    return None


def cleanup_column_catalog(target_table: str) -> None:
    """Remove the column vector catalog for a target table."""
    if not chroma_client:
        return
    
    try:
        collection_name = _get_collection_name(target_table)
        chroma_client.delete_collection(collection_name)
        print(f"[ColumnVectorStore] Cleaned up catalog for {target_table}")
    except Exception:
        pass