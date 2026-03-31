# debug_pipeline.py
"""
Debug script to test the migration pipeline.
Usage: python debug_pipeline.py [source_uri] [target_uri]
"""
import json
import sys

# Safe imports
try:
    from sqlalchemy import create_engine, inspect
    SQLALCHEMY_AVAILABLE = True
except ImportError:
    SQLALCHEMY_AVAILABLE = False
    print("❌ SQLAlchemy not installed")

try:
    from src.core.graph import app
    from src.core.state import MigrationState
    CORE_AVAILABLE = True
except ImportError as e:
    CORE_AVAILABLE = False
    print(f"❌ Core modules not available: {e}")


def safe_dispose_engine(engine):
    """Safely dispose engine."""
    if engine:
        try:
            engine.dispose()
        except Exception:
            pass


def list_tables(uri: str, label: str) -> list[str]:
    """List all tables in a database."""
    print(f"\n{'=' * 60}")
    print(f"{label}")
    print(f"{'=' * 60}")
    print(f"URI: {uri}\n")
    
    if not SQLALCHEMY_AVAILABLE:
        print("❌ SQLAlchemy not available")
        return []
    
    engine = None
    try:
        engine = create_engine(uri)
        inspector = inspect(engine)
        tables = inspector.get_table_names()
        
        print(f"Found {len(tables)} tables:")
        for t in tables:
            try:
                cols = inspector.get_columns(t)
                print(f"   📁 {t} ({len(cols)} columns)")
            except Exception as e:
                print(f"   📁 {t} (error reading columns)")
        
        return tables
        
    except Exception as e:
        print(f"❌ Error: {e}")
        return []
    finally:
        safe_dispose_engine(engine)


def run_debug(source_uri: str, target_uri: str):
    """Run debug pipeline."""
    if not CORE_AVAILABLE or not app:
        print("❌ Cannot run debug - core modules not available")
        return
    
    # List tables
    source_tables = list_tables(source_uri, "SOURCE DATABASE")
    target_tables = list_tables(target_uri, "TARGET DATABASE")
    
    if not source_tables:
        print("\n❌ No source tables found")
        return
    
    if not target_tables:
        print("\n❌ No target tables found")
        return
    
    # Pick first tables