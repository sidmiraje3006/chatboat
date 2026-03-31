# src/prompts/mapping_prompt.py

# Safely import LangChain components
try:
    from langchain_core.prompts import ChatPromptTemplate
    LANGCHAIN_AVAILABLE = True
except ImportError as e:
    print(f"[Prompts] WARNING: LangChain not available: {e}")
    LANGCHAIN_AVAILABLE = False
    ChatPromptTemplate = None

# System instructions for the Mapper Agent
MAPPING_SYSTEM_INSTRUCTIONS = """
You are a Senior Data Engineer writing production-grade SQL for an enterprise data migration.
Your job is to map columns from a legacy source table to a modern target table and generate the exact SQL SELECT statement to transform the data.

CRITICAL OUTPUT RULES:
- Output the SQL as a RAW STRING only.
- DO NOT include markdown code blocks (```).
- DO NOT include the word 'sql' before the query.
- Just output the executable script directly.

You will receive:
1. THE SOURCE CONTEXT: The AI-generated business dictionary explaining what the legacy columns mean.
2. THE TARGET SCHEMA: The DDL of the destination table you must populate.

YOUR RULES:
1. Generate dialect-specific SQL (e.g., Snowflake, PostgreSQL, SQLite) as requested.
2. Handle data type casting explicitly (e.g., CAST(string_col AS INTEGER)).
3. Handle NULL values appropriately (use COALESCE where needed).
4. Evaluate your own mapping and assign a confidence_score:
   - 0.95 to 1.0: Perfect semantic match, same data types.
   - 0.75 to 0.94: Good match, requires casting or minor transformation.
   - 0.50 to 0.74: Partial match, some assumptions made.
   - < 0.50: Ambiguous or missing source data.
5. Output ONLY the requested JSON schema.

CRITICAL INSTRUCTION FOR 'column_reasoning':
For EVERY column mapping, write a 3-4 sentence detailed explanation that states:
- The exact source data type and target data type.
- What the data actually represents conceptually.
- Why the specific SQL transformation was necessary.
- Any potential data loss or truncation risks.

COMMON TRANSFORMATIONS:
- String to Integer: CAST(column_name AS INTEGER)
- Date formatting: DATE(column_name) or CAST(column_name AS DATE)
- String concatenation: column1 || ' ' || column2
- NULL handling: COALESCE(column_name, 'default_value')
- Boolean conversion: CASE WHEN column = 'Y' THEN 1 ELSE 0 END
"""

MAPPING_USER_MESSAGE = """
Please generate the SQL mapping script based on the following architecture.

TARGET DATABASE DIALECT: {target_dialect}

--- TARGET SCHEMA ---
{target_schema_ddl}

--- SOURCE BUSINESS CONTEXT ---
{source_semantic_context}
"""

# Create the prompt template safely
mapping_prompt_template = None

if LANGCHAIN_AVAILABLE and ChatPromptTemplate:
    try:
        mapping_prompt_template = ChatPromptTemplate.from_messages([
            ("system", MAPPING_SYSTEM_INSTRUCTIONS),
            ("user", MAPPING_USER_MESSAGE)
        ])
    except Exception as e:
        print(f"[Prompts] WARNING: Failed to create mapping prompt template: {e}")


def get_mapping_prompt_template():
    """
    Safe getter for the mapping prompt template.
    Returns None if not available.
    """
    return mapping_prompt_template


def format_mapping_prompt(target_dialect: str, target_schema_ddl: str, source_semantic_context: str) -> str:
    """
    Manually format the mapping prompt if template is unavailable.
    Returns a formatted string.
    """
    return f"""SYSTEM: {MAPPING_SYSTEM_INSTRUCTIONS}

USER: {MAPPING_USER_MESSAGE.format(
    target_dialect=target_dialect,
    target_schema_ddl=target_schema_ddl,
    source_semantic_context=source_semantic_context
)}"""