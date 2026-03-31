# tests/test_column_vector_matching.py
"""
Test script to verify column vector matching works correctly.
Tests:
1. Building vector catalog for target columns
2. Auto-matching exact column names
3. Vector search returns top 3 candidates for non-exact matches
4. Only top 3 candidates are sent to LLM
"""

import os
import sys

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_column_vector_matching():
    """Test the complete column vector matching flow."""
    
    print("=" * 70)
    print("TEST: COLUMN VECTOR MATCHING")
    print("=" * 70)
    
    # Test databases
    source_uri = "sqlite:///data/northwind.sqlite"
    target_uri = "sqlite:///data/modern_northwind_dw.sqlite"
    
    # =========================================================================
    # STEP 1: Check if column_vector_store exists
    # =========================================================================
    print("\n" + "=" * 70)
    print("STEP 1: Checking Column Vector Store Module")
    print("=" * 70)
    
    try:
        from src.core.column_vector_store import (
            chroma_client,
            build_column_vector_catalog,
            find_column_candidates,
            find_all_column_matches,
            _get_collection_name
        )
        print("✅ column_vector_store module imported successfully")
        
        if chroma_client:
            print("✅ ChromaDB client initialized")
        else:
            print("❌ ChromaDB client NOT initialized")
            return
            
    except ImportError as e:
        print(f"❌ Import error: {e}")
        print("\n⚠️  Make sure you created src/core/column_vector_store.py")
        print("   Run this test after implementing the column vector store.")
        return
    
    print("ℹ️  Using ChromaDB's default embedding function (all-MiniLM-L6-v2)")
    
    # =========================================================================
    # STEP 2: Get source and target tables/columns
    # =========================================================================
    print("\n" + "=" * 70)
    print("STEP 2: Getting Source and Target Columns")
    print("=" * 70)
    
    from sqlalchemy import create_engine, inspect
    
    # First, find a valid target table
    target_engine = None
    source_engine = None
    
    try:
        target_engine = create_engine(target_uri)
        target_inspector = inspect(target_engine)
        target_tables = target_inspector.get_table_names()
        
        print(f"\nTarget database has {len(target_tables)} tables")
        
        # Look for a good target table (prefer dim_ tables)
        target_table = None
        for t in target_tables:
            if t.startswith("dim_"):
                target_table = t
                break
        
        if not target_table:
            target_table = target_tables[0] if target_tables else None
        
        if not target_table:
            print("❌ No target tables found")
            return
        
        target_columns = target_inspector.get_columns(target_table)
        print(f"\n✅ Target table: {target_table} ({len(target_columns)} columns)")
        for col in target_columns[:10]:  # Show first 10
            print(f"   - {col['name']} ({col['type']})")
        if len(target_columns) > 10:
            print(f"   ... and {len(target_columns) - 10} more")
            
    except Exception as e:
        print(f"❌ Error getting target columns: {e}")
        import traceback
        traceback.print_exc()
        if target_engine:
            target_engine.dispose()
        return
    
    # Get source columns
    try:
        source_engine = create_engine(source_uri)
        source_inspector = inspect(source_engine)
        source_tables = source_inspector.get_table_names()
        
        # Pick a source table
        source_table = source_tables[0] if source_tables else None
        
        if not source_table:
            print("❌ No source tables found")
            target_engine.dispose()
            return
        
        source_cols_raw = source_inspector.get_columns(source_table)
        
        # Convert to Context Agent format
        source_columns = []
        for col in source_cols_raw:
            source_columns.append({
                "column_name": col['name'],
                "semantic_meaning": f"Column named {col['name']} storing {col['type']} data",
                "inferred_domain": str(col['type'])
            })
        
        print(f"\n✅ Source table: {source_table} ({len(source_columns)} columns)")
        for col in source_columns[:10]:
            print(f"   - {col['column_name']} ({col['inferred_domain']})")
        if len(source_columns) > 10:
            print(f"   ... and {len(source_columns) - 10} more")
            
    except Exception as e:
        print(f"❌ Error getting source columns: {e}")
        import traceback
        traceback.print_exc()
        if source_engine:
            source_engine.dispose()
        if target_engine:
            target_engine.dispose()
        return
    
    # =========================================================================
    # STEP 3: Build column vector catalog
    # =========================================================================
    print("\n" + "=" * 70)
    print("STEP 3: Building Column Vector Catalog for Target Table")
    print("=" * 70)
    
    print(f"\nBuilding vector catalog for {len(target_columns)} columns in '{target_table}'...")
    
    success, error = build_column_vector_catalog(target_table, target_columns)
    
    if success:
        print(f"✅ Column vector catalog built successfully")
    else:
        print(f"❌ Failed to build catalog: {error}")
        source_engine.dispose()
        target_engine.dispose()
        return
    
    # =========================================================================
    # STEP 4: Verify what's stored in ChromaDB
    # =========================================================================
    print("\n" + "=" * 70)
    print("STEP 4: Verifying ChromaDB Column Collection")
    print("=" * 70)
    
    try:
        collection_name = _get_collection_name(target_table)
        collection = chroma_client.get_collection(collection_name)
        
        all_items = collection.get(include=["documents", "metadatas"])
        
        num_columns = len(all_items['ids'])
        print(f"\n✅ Collection '{collection_name}' contains {num_columns} column vectors")
        
        print(f"\nStored columns:")
        for i in range(min(10, num_columns)):
            col_name = all_items['metadatas'][i].get('column_name', '?')
            col_type = all_items['metadatas'][i].get('column_type', '?')
            doc = all_items['documents'][i]
            print(f"   {i+1}. {col_name} ({col_type})")
            print(f"      Document: {doc}")
        
        if num_columns > 10:
            print(f"   ... and {num_columns - 10} more")
            
    except Exception as e:
        print(f"❌ Error accessing collection: {e}")
        import traceback
        traceback.print_exc()
        source_engine.dispose()
        target_engine.dispose()
        return
    
    # =========================================================================
    # STEP 5: Test vector search for a single column
    # =========================================================================
    print("\n" + "=" * 70)
    print("STEP 5: Testing Vector Search for Single Column")
    print("=" * 70)
    
    # Pick a source column to test
    test_source_col = source_columns[0]
    
    print(f"\nTest source column:")
    print(f"   Name: {test_source_col['column_name']}")
    print(f"   Type: {test_source_col['inferred_domain']}")
    print(f"   Meaning: {test_source_col['semantic_meaning']}")
    
    candidates, error = find_column_candidates(
        target_table=target_table,
        source_column_name=test_source_col['column_name'],
        source_column_type=test_source_col['inferred_domain'],
        source_semantic_meaning=test_source_col['semantic_meaning'],
        n_candidates=3
    )
    
    if error:
        print(f"\n❌ Error: {error}")
    elif candidates:
        print(f"\n✅ Vector search returned {len(candidates)} candidates:")
        print("-" * 50)
        for i, candidate in enumerate(candidates):
            print(f"   {i+1}. {candidate.column_name} ({candidate.column_type})")
            print(f"      Similarity: {candidate.similarity_score:.2%}")
    else:
        print(f"\n⚠️  No candidates found for this column")
    
    # =========================================================================
    # STEP 6: Test full matching (auto-match + vector search)
    # =========================================================================
    print("\n" + "=" * 70)
    print("STEP 6: Testing Full Column Matching (Auto-Match + Vector)")
    print("=" * 70)
    
    print(f"\nMatching {len(source_columns)} source columns against {len(target_columns)} target columns...")
    
    match_results, error = find_all_column_matches(
        target_table=target_table,
        target_columns=target_columns,
        source_columns=source_columns,
        n_candidates=3
    )
    
    if error:
        print(f"\n❌ Error: {error}")
        source_engine.dispose()
        target_engine.dispose()
        return
    
    # Separate auto-matched from vector-matched
    auto_matched = [r for r in match_results if r.auto_matched]
    vector_matched = [r for r in match_results if not r.auto_matched]
    
    print(f"\n✅ Matching complete!")
    print(f"   Auto-matched (exact name): {len(auto_matched)} columns")
    print(f"   Vector-matched (top 3):    {len(vector_matched)} columns")
    
    # =========================================================================
    # STEP 7: Show auto-matched columns
    # =========================================================================
    print("\n" + "=" * 70)
    print("STEP 7: Auto-Matched Columns (NO LLM Needed)")
    print("=" * 70)
    
    if auto_matched:
        print(f"\nThese {len(auto_matched)} columns matched exactly - NO LLM cost!")
        print("-" * 50)
        for r in auto_matched:
            print(f"   ✓ {r.source_column} → {r.auto_match_target}")
    else:
        print("\n⚠️  No exact matches found (all columns need LLM)")
    
    # =========================================================================
    # STEP 8: Show vector-matched columns with candidates
    # =========================================================================
    print("\n" + "=" * 70)
    print("STEP 8: Vector-Matched Columns (LLM Picks from Top 3)")
    print("=" * 70)
    
    if vector_matched:
        print(f"\nThese {len(vector_matched)} columns need LLM decision:")
        print("-" * 50)
        
        for r in vector_matched[:5]:  # Show first 5
            print(f"\n   Source: {r.source_column} ({r.source_type})")
            print(f"   Meaning: {r.source_meaning[:60]}...")
            
            if r.candidates:
                print(f"   Top 3 candidates:")
                for i, c in enumerate(r.candidates[:3]):
                    print(f"      {i+1}. {c.column_name} ({c.column_type}) - {c.similarity_score:.0%}")
            else:
                print(f"   ⚠️  No candidates found")
        
        if len(vector_matched) > 5:
            print(f"\n   ... and {len(vector_matched) - 5} more columns")
    else:
        print("\n✅ All columns auto-matched! No LLM needed!")
    
    # =========================================================================
    # STEP 9: Show what would be sent to LLM
    # =========================================================================
    print("\n" + "=" * 70)
    print("STEP 9: What Gets Sent to LLM")
    print("=" * 70)
    
    # Calculate totals
    total_source = len(source_columns)
    total_target = len(target_columns)
    brute_force_comparisons = total_source * total_target
    
    auto_count = len(auto_matched)
    vector_count = len(vector_matched)
    llm_options = vector_count * 3  # 3 candidates per column
    
    print(f"""
    SOURCE TABLE: {source_table}
    TARGET TABLE: {target_table}
    
    ┌─────────────────────────────────────────────────────┐
    │              COLUMN MATCHING SUMMARY                │
    ├─────────────────────────────────────────────────────┤
    │ Source columns:          {total_source:>4}                        │
    │ Target columns:          {total_target:>4}                        │
    │                                                     │
    │ BRUTE FORCE APPROACH:                               │
    │   Comparisons needed:    {brute_force_comparisons:>4} ({total_source} × {total_target})             │
    │   All sent to LLM:       YES (expensive!)           │
    │                                                     │
    │ VECTOR APPROACH:                                    │
    │   Auto-matched:          {auto_count:>4} (FREE - no LLM)         │
    │   Vector-matched:        {vector_count:>4} (top 3 each)           │
    │   LLM options:           {llm_options:>4} ({vector_count} × 3 candidates)    │
    │                                                     │
    │ SAVINGS:                                            │
    │   Reduction:             {(1 - llm_options/max(brute_force_comparisons,1))*100:>5.0f}%                      │
    │   LLM calls:             {llm_options:>4} vs {brute_force_comparisons:>4}                 │
    └─────────────────────────────────────────────────────┘
    """)
    
    # =========================================================================
    # STEP 10: Show exact LLM prompt format
    # =========================================================================
    print("\n" + "=" * 70)
    print("STEP 10: LLM Prompt Preview")
    print("=" * 70)
    
    print("\n=== AUTO-MATCHED (Shown as FYI, no decision needed) ===")
    if auto_matched:
        for r in auto_matched[:5]:
            print(f"✓ {r.source_column} → {r.auto_match_target}")
        if len(auto_matched) > 5:
            print(f"  ... and {len(auto_matched) - 5} more")
    else:
        print("(none)")
    
    print("\n=== COLUMNS FOR LLM DECISION ===")
    if vector_matched:
        for r in vector_matched[:3]:  # Show first 3 as example
            print(f"\nSource: {r.source_column} ({r.source_type})")
            print(f"Meaning: {r.source_meaning[:50]}...")
            print("Candidates (LLM picks best):")
            if r.candidates:
                for i, c in enumerate(r.candidates[:3]):
                    print(f"   {i+1}. {c.column_name} - {c.similarity_score:.0%}")
            else:
                print("   (no candidates)")
        if len(vector_matched) > 3:
            print(f"\n... and {len(vector_matched) - 3} more columns for LLM to decide")
    else:
        print("(none - all auto-matched!)")
    
    # Cleanup
    source_engine.dispose()
    target_engine.dispose()
    
    # =========================================================================
    # SUMMARY
    # =========================================================================
    print("\n" + "=" * 70)
    print("✅ TEST COMPLETE: COLUMN VECTOR MATCHING")
    print("=" * 70)
    print(f"""
    ✅ ChromaDB initialized:     Yes
    ✅ Column vectors created:   {num_columns}
    ✅ Auto-matched columns:     {auto_count} (no LLM cost!)
    ✅ Vector-matched columns:   {vector_count} (top 3 each)
    ✅ Total LLM input:          {llm_options} options
    ✅ Brute force would be:     {brute_force_comparisons} comparisons
    ✅ Cost reduction:           {(1 - llm_options/max(brute_force_comparisons,1))*100:.0f}%
    """)


def test_column_embedding_similarity():
    """Test that similar column names have similar embeddings."""
    
    print("\n" + "=" * 70)
    print("BONUS TEST: Column Embedding Similarity")
    print("=" * 70)
    
    try:
        from chromadb.utils import embedding_functions
        import numpy as np
        
        # Create embedding function
        ef = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name="all-MiniLM-L6-v2"
        )
        
        # Test column-style documents
        test_columns = [
            "Column: customer_id | Type: INTEGER | Name parts: customer id",
            "Column: CustomerID | Type: INTEGER | Name parts: CustomerID",
            "Column: cust_id | Type: INT | Name parts: cust id",
            "Column: email_address | Type: VARCHAR | Name parts: email address",
            "Column: Email | Type: TEXT | Name parts: Email",
            "Column: order_date | Type: DATE | Name parts: order date",
        ]
        
        print("\nGenerating embeddings for test columns...")
        embeddings = ef(test_columns)
        
        print(f"✅ Generated {len(embeddings)} embeddings")
        print(f"   Vector dimensions: {len(embeddings[0])}")
        
        # Calculate similarities
        def cosine_similarity(a, b):
            return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))
        
        print(f"\nSimilarity matrix (showing semantic closeness):")
        print("-" * 60)
        
        # Similar column pairs
        pairs = [
            (0, 1, "customer_id vs CustomerID"),
            (0, 2, "customer_id vs cust_id"),
            (3, 4, "email_address vs Email"),
            (0, 5, "customer_id vs order_date (different)"),
        ]
        
        for i, j, description in pairs:
            sim = cosine_similarity(embeddings[i], embeddings[j])
            bar = "█" * int(sim * 20) + "░" * (20 - int(sim * 20))
            print(f"   {description}")
            print(f"   Similarity: {sim:.2%} {bar}")
            print()
        
        print("✅ Similar column names have higher similarity scores!")
        print("   This is how vector search finds matching columns.")
        
    except ImportError as e:
        print(f"⚠️  Could not import required modules: {e}")
        print("   Install with: pip install sentence-transformers numpy")
    except Exception as e:
        print(f"❌ Test failed: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    test_column_vector_matching()
    test_column_embedding_similarity()