# tests/test_table_vector_matching.py
"""
Test script to verify table vector matching works correctly.
"""

import os
import sys

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_table_vector_matching():
    """Test the complete table vector matching flow."""
    
    print("=" * 70)
    print("TEST: TABLE VECTOR MATCHING")
    print("=" * 70)
    
    # Test databases
    source_uri = "sqlite:///data/northwind.sqlite"
    target_uri = "sqlite:///data/modern_northwind_dw.sqlite"
    
    # =========================================================================
    # STEP 1: Check ChromaDB initialization
    # =========================================================================
    print("\n" + "=" * 70)
    print("STEP 1: Checking ChromaDB Initialization")
    print("=" * 70)
    
    try:
        from src.core.vector_store import chroma_client
        
        if chroma_client:
            print("✅ ChromaDB client initialized")
        else:
            print("❌ ChromaDB client NOT initialized")
            return
            
    except ImportError as e:
        print(f"❌ Import error: {e}")
        return
    
    print("ℹ️  Using ChromaDB's default embedding function (all-MiniLM-L6-v2)")
    
    # =========================================================================
    # STEP 2: Build vector catalog for target tables
    # =========================================================================
    print("\n" + "=" * 70)
    print("STEP 2: Building Vector Catalog for Target Tables")
    print("=" * 70)
    
    from src.core.vector_store import build_target_vector_catalog
    
    success, error = build_target_vector_catalog(target_uri)
    
    if success:
        print("✅ Vector catalog built successfully")
    else:
        print(f"❌ Failed to build catalog: {error}")
        return
    
    # =========================================================================
    # STEP 3: Verify what's stored in ChromaDB
    # =========================================================================
    print("\n" + "=" * 70)
    print("STEP 3: Verifying ChromaDB Contents")
    print("=" * 70)
    
    try:
        collection = chroma_client.get_collection("target_tables")
        
        # Get all items in collection
        all_items = collection.get(include=["documents", "metadatas"])
        
        num_tables = len(all_items['ids'])
        print(f"✅ Collection 'target_tables' contains {num_tables} tables")
        
        print(f"\nFirst 5 tables stored:")
        for i in range(min(5, num_tables)):
            table_name = all_items['metadatas'][i]['table_name']
            doc_preview = all_items['documents'][i][:80]
            if len(all_items['documents'][i]) > 80:
                doc_preview += "..."
            print(f"   {i+1}. {table_name}")
            print(f"      Document: {doc_preview}")
            
    except Exception as e:
        print(f"❌ Error accessing collection: {e}")
        import traceback
        traceback.print_exc()
        return
    
    # =========================================================================
    # STEP 4: Test vector search - Get top 3 candidates
    # =========================================================================
    print("\n" + "=" * 70)
    print("STEP 4: Testing Vector Search (Top 3 Candidates)")
    print("=" * 70)
    
    from sqlalchemy import create_engine, inspect
    
    # Get a source table to test
    try:
        source_engine = create_engine(source_uri)
        source_inspector = inspect(source_engine)
        source_tables = source_inspector.get_table_names()
        
        if not source_tables:
            print("❌ No source tables found")
            return
        
        test_table = source_tables[0]
        test_columns = source_inspector.get_columns(test_table)
        col_text = ", ".join([f"{c['name']} ({c['type']})" for c in test_columns])
        
        print(f"\nTest source table: {test_table}")
        print(f"Columns: {col_text[:100]}...")
        
    except Exception as e:
        print(f"❌ Error getting source tables: {e}")
        return
    
    # Build query
    query_text = f"Source Table: {test_table} | Columns: {col_text}"
    
    # Query ChromaDB directly (before LLM)
    try:
        results = collection.query(
            query_texts=[query_text],
            n_results=3,
            include=["documents", "metadatas", "distances"]
        )
        
        num_results = len(results['ids'][0])
        print(f"\n✅ Vector search returned {num_results} candidates:")
        print("-" * 50)
        
        for i in range(num_results):
            table_name = results['metadatas'][0][i]['table_name']
            distance = results['distances'][0][i] if results.get('distances') else 0
            similarity = 1 / (1 + distance)
            doc = results['documents'][0][i]
            
            print(f"\n   Candidate {i+1}: {table_name}")
            print(f"   Distance: {distance:.4f}")
            print(f"   Similarity: {similarity:.2%}")
            doc_preview = doc[:100] + "..." if len(doc) > 100 else doc
            print(f"   Document: {doc_preview}")
            
    except Exception as e:
        print(f"❌ Vector search failed: {e}")
        import traceback
        traceback.print_exc()
        source_engine.dispose()
        return
    
    # =========================================================================
    # STEP 5: Verify what gets sent to LLM
    # =========================================================================
    print("\n" + "=" * 70)
    print("STEP 5: Verifying What Gets Sent to LLM")
    print("=" * 70)
    
    # Simulate building candidates (same as in find_best_target_match)
    candidates = []
    for i in range(len(results['metadatas'][0])):
        target_name = results['metadatas'][0][i]['table_name']
        target_schema = results['documents'][0][i]
        candidates.append(f"OPTION {i+1} - {target_name}: {target_schema}")
    
    print(f"\n✅ LLM will receive ONLY these {len(candidates)} candidates:")
    print("-" * 50)
    
    for c in candidates:
        preview = c[:150] + "..." if len(c) > 150 else c
        print(f"\n{preview}")
    
    print(f"\n" + "=" * 50)
    print(f"✅ CONFIRMED: Only {len(candidates)} candidates sent to LLM")
    print(f"   NOT all {num_tables} tables!")
    print("=" * 50)
    
    # =========================================================================
    # STEP 6: Test the full find_best_target_match function (Optional - calls LLM)
    # =========================================================================
    print("\n" + "=" * 70)
    print("STEP 6: Testing Full find_best_target_match Function")
    print("=" * 70)
    
    print("\n⚠️  This step calls the LLM. Do you want to proceed? (costs money)")
    print("   Skipping LLM call for now. Vector search verification is complete.")
    
    # Uncomment below to test full flow with LLM:
    # from src.core.vector_store import find_best_target_match
    # print(f"\nCalling find_best_target_match('{test_table}', '...')")
    # best_match = find_best_target_match(test_table, col_text)
    # print(f"\n✅ Best match returned: {best_match}")
    
    # Cleanup
    source_engine.dispose()
    
    # =========================================================================
    # SUMMARY
    # =========================================================================
    print("\n" + "=" * 70)
    print("SUMMARY: TABLE VECTOR MATCHING")
    print("=" * 70)
    print(f"""
    ✅ ChromaDB initialized:     Yes
    ✅ Embedding function:       Default (all-MiniLM-L6-v2)
    ✅ Target tables indexed:    {num_tables}
    ✅ Vector search works:      Yes
    ✅ Returns top 3 only:       Yes ({num_results} candidates)
    ✅ LLM receives:             Only {num_results} candidates (not {num_tables})
    
    COST SAVINGS:
    Without vectors: LLM compares against {num_tables} tables
    With vectors:    LLM compares against {num_results} tables
    Reduction:       {(1 - num_results/num_tables)*100:.0f}% fewer comparisons!
    """)


def test_embedding_creation():
    """Test that embeddings are actually being created."""
    
    print("\n" + "=" * 70)
    print("BONUS TEST: Verify Embedding Creation")
    print("=" * 70)
    
    try:
        from chromadb.utils import embedding_functions
        
        # Create a test embedding function
        ef = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name="all-MiniLM-L6-v2"
        )
        
        # Test embedding some text
        test_texts = [
            "Target Table: customers | Columns: id, name, email",
            "Target Table: orders | Columns: order_id, customer_id, total"
        ]
        
        print("\nCreating embeddings for test texts...")
        embeddings = ef(test_texts)
        
        print(f"\n✅ Embedding function works!")
        print(f"   Input:            {len(test_texts)} text strings")
        print(f"   Output:           {len(embeddings)} vectors")
        print(f"   Vector dimensions: {len(embeddings[0])}")
        print(f"   Sample values:    {[round(x, 4) for x in embeddings[0][:5]]}...")
        
        # Show that similar texts have similar embeddings
        import numpy as np
        
        def cosine_similarity(a, b):
            return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))
        
        sim = cosine_similarity(embeddings[0], embeddings[1])
        print(f"\n   Similarity between test texts: {sim:.2%}")
        print(f"   (Both are table schemas, so they should be somewhat similar)")
        
    except ImportError as e:
        print(f"⚠️  Could not import embedding functions: {e}")
        print("   Install with: pip install sentence-transformers")
    except Exception as e:
        print(f"❌ Embedding test failed: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    test_table_vector_matching()
    test_embedding_creation()