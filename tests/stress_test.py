import sqlite3
import random
import os

# Create the data directory if it doesn't exist
os.makedirs("data", exist_ok=True)

def generate_massive_databases(num_tables=100):
    print(f"🏗️ Generating massive {num_tables}-table databases...")
    
    # Connect to new SQLite files
    legacy_conn = sqlite3.connect("data/massive_legacy.sqlite")
    modern_conn = sqlite3.connect("data/massive_modern.sqlite")
    
    legacy_cursor = legacy_conn.cursor()
    modern_cursor = modern_conn.cursor()
    
    # Data types to randomize
    legacy_types = ["VARCHAR(50)", "VARCHAR2(100)", "NUMBER(10,2)", "DATETIME", "CHAR(1)"]
    modern_types = ["TEXT", "INTEGER", "NUMERIC", "DATE", "BOOLEAN"]
    
    for i in range(1, num_tables + 1):
        # 1. Generate Table Names
        legacy_table = f"LEGACY_SYS_TBL_{i}"
        modern_table = f"dim_modern_entity_{i}"
        
        # 2. Generate Columns
        legacy_cols = [f"COL_{j}_{random.choice(['STR', 'NUM', 'DT'])} {random.choice(legacy_types)}" for j in range(5)]
        modern_cols = [f"field_{j} {random.choice(modern_types)}" for j in range(5)]
        
        # Add a primary key to make it realistic
        legacy_cols.insert(0, "ID_PK NUMBER")
        modern_cols.insert(0, "id INTEGER PRIMARY KEY")
        
        # 3. Create the Tables
        legacy_cursor.execute(f"CREATE TABLE {legacy_table} ({', '.join(legacy_cols)})")
        modern_cursor.execute(f"CREATE TABLE {modern_table} ({', '.join(modern_cols)})")
        
        # 4. Insert 5 rows of dummy data so the AI Profiler has data to read
        for row_id in range(1, 6):
            # Just inserting simple string/number dummy data for the test
            dummy_vals = [str(row_id)] + [f"'{random.randint(100,999)}'" for _ in range(5)]
            legacy_cursor.execute(f"INSERT INTO {legacy_table} VALUES ({', '.join(dummy_vals)})")
            
    # Commit and close
    legacy_conn.commit()
    modern_conn.commit()
    legacy_conn.close()
    modern_conn.close()

    print(" Stress Test Databases Created!")
    print(" data/massive_legacy.sqlite")
    print(" data/massive_modern.sqlite")

if __name__ == "__main__":
    generate_massive_databases(100) # Change this to 500 if you want to really push it!