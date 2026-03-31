# tests/test_full_pipeline_with_vectors.py
"""
Test the complete pipeline with both table and column vector matching.
Shows exactly what goes to LLM at each stage.
"""

import os
import sys
import json

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_full_pipeline():
    """Test complete table + column matching pipeline."""
    
    print("=" * 70)
    print("TEST: FULL PIPELINE WITH VECTOR MATCHING")
    print("=" * 70)
    
    # Test databases
    source_uri = "sqlite:///data/northwind.sqlite"
    target_uri = "sqlite:///data/modern_northwind_dw.sqlite"
    
    # =========================================================================
    # PHASE 1: TABLE MATCHING
    # =========================================================================
    print("\n" + "=" * 70)
    print("PHASE 1: TABLE VECTOR MATCHING")
    print("=" * 70)
    
    from sqlalchemy import create_engine, inspect
    from src.core.vector_store import build_target_vector_catalog, find_best_target_match
    
    # Build table vector catalog
    print("\n1.1 Building table vector catalog...")
    success, error = build_target_vector_catalog(target_uri)
    print(f"     Result: {'✅ Success' if success else f'❌ Failed: {error}'}")
    
    # Get source tables
    source_engine = create_engine(source_uri)
    source_inspector = inspect(source_engine)
    source_tables = source_inspector.get_table_names()
    
    print(f"\n1.2 Found {len(source_tables)} source tables")
    
    # Match first table as example
    test_source_table = source_tables[0]
    source_cols = source_inspector.get_columns(test_source_table)
    col_text = ", ".join([f"{c['name']} ({c['type']})" for c in source_cols])
    
    print(f"\n1.3 Matching source table: {test_source_table}")
    print(f"     Columns: {col_text[:80]}...")
    
    # This is where LLM gets called with only top 3 candidates
    print(f"\n1.4 Finding best target match (vector search + LLM rerank)...")
    best_target = find_best_target_match(test_source_table, col_text)
    
    print(f"\n     ✅ Best match: {test_source_table} → {best_target}")
    
    source_engine.dispose()
    
    # =========================================================================
    # PHASE 2: COLUMN MATCHING
    # =========================================================================
    print("\n" + "=" * 70)
    print("PHASE 2: COLUMN VECTOR MATCHING")
    print("=" * 70)
    
    try:
        from src.core.column_vector_store import (
            build_column_vector_catalog,
            find_all_column_matches
        )
    except ImportError as e:
        print(f"\n⚠️  Column vector store not implemented yet: {e}")
        print("   Run this test after creating src/core/column_vector_store.py")
        return
    
    # Get columns for matched tables
    target_engine = create_engine(target_uri)
    target_inspector = inspect(target_engine)
    
    # Check if target table exists
    if best_target not in target_inspector.get_table_names() and best_target != "No Match":
        print(f"\n⚠️  Target table '{best_target}' not found. Using first available.")
        best_target = target_inspector.get_table_names()[0]
    
    target_columns = target_inspector.get_columns(best_target)
    
    source_engine = create_engine(source_uri)
    source_inspector = inspect(source_engine)
    source_cols_raw = source_inspector.get_columns(test_source_table)
    
    # Convert to Context Agent format
    source_columns = []
    for col in source_cols_raw:
        source_columns.append({
            "column_name": col['name'],
            "semantic_meaning": f"Column {col['name']} containing {col['type']} data",
            "inferred_domain": str(col['type'])
        })
    
    print(f"\n2.1 Source: {test_source_table} ({len(source_columns)} columns)")
    print(f"    Target: {best_target} ({len(target_columns)} columns)")
    
    # Build column vector catalog
    print(f"\n2.2 Building column vector catalog...")
    success, error = build_column_vector_catalog(best_target, target_columns)
    print(f"     Result: {'✅ Success' if success else f'❌ Failed: {error}'}")
    
    # Match columns
    print(f"\n2.3 Matching columns (auto-match + vector search)...")
    match_results, error = find_all_column_matches(
        target_table=best_target,
        target_columns=target_columns,
        source_columns=source_columns,
        n_candidates=3
    )
    
    if error:
        print(f"     ❌ Error: {error}")
        source_engine.dispose()
        target_engine.dispose()
        return
    
    auto_matched = [r for r in match_results if r.auto_matched]
    vector_matched = [r for r in match_results if not r.auto_matched]
    
    print(f"\n2.4 Column matching results:")
    print(f"     Auto-matched: {len(auto_matched)} columns (no LLM needed)")
    print(f"     Vector-matched: {len(vector_matched)} columns (LLM picks from top 3)")
    
    # =========================================================================
    # SUMMARY: WHAT GOES TO LLM
    # =========================================================================
    print("\n" + "=" * 70)
    print("SUMMARY: LLM USAGE")
    print("=" * 70)
    
    # Table matching
    target_engine2 = create_engine(target_uri)
    target_inspector2 = inspect(target_engine2)
    total_target_tables = len(target_inspector2.get_table_names())
    target_engine2.dispose()
    
    print(f"""
    TABLE MATCHING:
    ---------------
    Total target tables:     {total_target_tables}
    Sent to LLM:            3 candidates only
    Reduction:              {(1 - 3/total_target_tables)*100:.0f}%
    
    COLUMN MATCHING:
    ----------------
    Source columns:         {len(source_columns)}
    Target columns:         {len(target_columns)}
    Brute force would be:   {len(source_columns) * len(target_columns)} comparisons
    
    Auto-matched:           {len(auto_matched)} (FREE - no LLM)
    Vector-matched:         {len(vector_matched)} × 3 candidates = {len(vector_matched) * 3} options
    
    Total LLM input:        {len(vector_matched) * 3} options
    Reduction:              {(1 - (len(vector_matched) * 3)/(len(source_columns) * len(target_columns)))*100:.0f}%
    """)
    
    # =========================================================================
    # SHOW EXACT LLM INPUT
    # =========================================================================
    print("\n" + "=" * 70)
    print("EXACT LLM INPUT FOR COLUMN MAPPING")
    print("=" * 70)
    
    print("\n=== AUTO-MATCHED (Shown to LLM as FYI) ===")
    for r in auto_matched:
        print(f"✓ {r.source_column} → {r.auto_match_target}")
    
    print("\n=== COLUMNS FOR LLM DECISION ===")
    for r in vector_matched:
        print(f"\nSource: {r.source_column} ({r.source_type})")
        print(f"Meaning: {r.source_meaning[:60]}...")
        print("Candidates (LLM picks best):")
        for i, c in enumerate(r.candidates[:3]):
            print(f"   {i+1}. {c.column_name} ({c.column_type}) - {c.similarity_score:.0%}")
    
    # Cleanup
    source_engine.dispose()
    target_engine.dispose()
    
    print("\n" + "=" * 70)
    print("✅ TEST COMPLETE")
    print("=" * 70)


if __name__ == "__main__":
    test_full_pipeline()