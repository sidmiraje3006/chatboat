import sqlite3
import random
import os

os.makedirs("data", exist_ok=True)

def generate_northwind_dw():
    print("🏗️ Building the Modern Northwind Data Warehouse Target...")
    
    # Create the target SQLite database
    conn = sqlite3.connect("data/modern_northwind_dw.sqlite")
    cursor = conn.cursor()
    
    # --- 1. THE REAL TARGET TABLES (Modern Star Schema) ---
    real_tables = {
        "dim_customer": "customer_sk INTEGER PRIMARY KEY, customer_uuid TEXT, company_name TEXT, contact_person TEXT, contact_role TEXT, address_line TEXT, city TEXT, state_province TEXT, postal_code TEXT, country TEXT, support_phone TEXT",
        "dim_employee": "employee_sk INTEGER PRIMARY KEY, first_name TEXT, last_name TEXT, job_title TEXT, dob DATE, date_hired DATE, base_city TEXT, base_country TEXT",
        "fact_sales": "sales_sk INTEGER PRIMARY KEY, order_uuid TEXT, customer_sk INTEGER, employee_sk INTEGER, transaction_date DATE, delivery_deadline DATE, actual_ship_date DATE, logistics_provider_id INTEGER, shipping_fee NUMERIC",
        "fact_sales_line_item": "line_item_sk INTEGER PRIMARY KEY, sales_sk INTEGER, product_sk INTEGER, unit_price NUMERIC, ordered_quantity INTEGER, applied_discount NUMERIC",
        "dim_product": "product_sk INTEGER PRIMARY KEY, product_name TEXT, supplier_sk INTEGER, category_sk INTEGER, packaging_type TEXT, unit_cost NUMERIC, retail_price NUMERIC, current_inventory INTEGER, on_order_qty INTEGER, reorder_threshold INTEGER, is_active BOOLEAN",
        "dim_category": "category_sk INTEGER PRIMARY KEY, category_name TEXT, description TEXT",
        "dim_supplier": "supplier_sk INTEGER PRIMARY KEY, vendor_name TEXT, contact_name TEXT, city TEXT, country TEXT",
        "dim_shipper": "shipper_sk INTEGER PRIMARY KEY, logistics_company TEXT, dispatch_phone TEXT"
    }
    
    for table_name, schema in real_tables.items():
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(f"CREATE TABLE {table_name} ({schema})")
        print(f"  ✅ Created true target: {table_name}")

    # --- 2. THE NOISE TABLES (To test the Vector Database) ---
    print("\n🌪️ Generating 100 noise tables to stress-test ChromaDB...")
    noise_prefixes = ["sys_log_", "temp_backup_", "archive_2020_", "stg_raw_", "dim_legacy_"]
    noise_types = ["TEXT", "INTEGER", "NUMERIC", "DATE", "BOOLEAN"]
    
    for i in range(1, 101):
        table_name = f"{random.choice(noise_prefixes)}table_{i}"
        cols = [f"id INTEGER PRIMARY KEY"]
        # Generate 4-8 random columns
        for j in range(random.randint(4, 8)):
            cols.append(f"random_field_{j} {random.choice(noise_types)}")
            
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(f"CREATE TABLE {table_name} ({', '.join(cols)})")
        
    conn.commit()
    conn.close()
    print("\n🎯 Target Database Created Successfully!")
    print("📁 Target URI: sqlite:///data/modern_northwind_dw.sqlite")

if __name__ == "__main__":
    generate_northwind_dw()