import sqlite3
import os

# Ensure the data folder exists
os.makedirs("data", exist_ok=True)

print("Building P&C Insurance databases...")

# ==========================================
# 1. THE LEGACY SOURCE DATABASE (Messy, cryptic)
# ==========================================
conn_legacy = sqlite3.connect("data/legacy_insurance.sqlite")
cursor_legacy = conn_legacy.cursor()

# Create a cryptic table with bad data types and abbreviations
cursor_legacy.execute('''
    CREATE TABLE POL_MASTER (
        POL_ID INTEGER PRIMARY KEY,
        POL_NUM TEXT,
        INS_NM TEXT,           -- Insured Name
        DOB_STR TEXT,          -- Date of birth stored as string (YYYY/MM/DD)
        PHN_NUM TEXT,          -- Phone number (PII to test Redactor)
        PREM_AMT REAL,         -- Premium Amount
        COV_TYP VARCHAR(2),    -- 'AU' for Auto, 'HO' for Home
        EFF_DT TEXT            -- Effective Date (YYYY/MM/DD)
    )
''')

# Insert sample P&C data 
cursor_legacy.executemany('''
    INSERT INTO POL_MASTER VALUES (?, ?, ?, ?, ?, ?, ?, ?)
''', [
    (1001, 'POL-99182', 'Aarav Sharma', '1988/04/12', '+91-9876543210', 15000.50, 'AU', '2025/01/15'),
    (1002, 'POL-44521', 'Priya Patel', '1992/11/05', '+91-9123456789', 8500.00, 'HO', '2024/06/20'),
    (1003, 'POL-33211', 'Vikram Singh', '1975/08/30', '+91-9988776655', 22000.75, 'AU', '2025/03/01')
])
conn_legacy.commit()
conn_legacy.close()
print("✅ Created legacy POL_MASTER table in data/legacy_insurance.sqlite")

# ==========================================
# 2. THE MODERN TARGET DATABASE (Clean, strict)
# ==========================================
conn_modern = sqlite3.connect("data/modern_insurance.sqlite")
cursor_modern = conn_modern.cursor()

# Create a clean, modern schema for the data warehouse
cursor_modern.execute('''
    CREATE TABLE dim_policy (
        policy_id INTEGER PRIMARY KEY,
        policy_number VARCHAR(50),
        insured_full_name VARCHAR(100),
        date_of_birth DATE,
        contact_number VARCHAR(20),
        annual_premium NUMERIC(10, 2),
        policy_line_of_business VARCHAR(50),
        policy_start_date DATE
    )
''')
conn_modern.commit()
conn_modern.close()
print(" Created modern dim_policy table in data/modern_insurance.sqlite")