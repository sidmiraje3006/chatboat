# src/prompts/context_prompt.py

# Safely import LangChain components
try:
    from langchain_core.prompts import ChatPromptTemplate
    LANGCHAIN_AVAILABLE = True
except ImportError as e:
    print(f"[Prompts] WARNING: LangChain not available: {e}")
    LANGCHAIN_AVAILABLE = False
    ChatPromptTemplate = None

# System instructions for the Context Agent
CONTEXT_SYSTEM_INSTRUCTIONS = """
You are a Senior Enterprise Data Architect and Business Analyst. 
Your objective is to analyze a legacy database table and deduce the real-world business meaning of its cryptic columns.

You will be provided with three pieces of context:
1. THE SCHEMA: The DDL showing column names, primary keys, and data types.
2. THE STATISTICS: Mathematical profiling (null counts, unique counts) to help you infer the column's purpose. 
   - A column with 100% uniqueness is likely a primary identifier.
   - A column with few unique values might be a category or status field.
   - High null counts suggest optional fields.
3. MASKED SAMPLE DATA: Sample rows where PII has been replaced with semantic tags (e.g., [PERSON], [EMAIL_ADDRESS], [CREDIT_CARD]). 
   Use these tags as hints for the column's business logic.

YOUR RULES:
- Do not guess if the data is completely ambiguous. Use "Unknown" if necessary.
- Focus on the business domain (e.g., E-commerce, Finance, Healthcare) implied by the table name and data.
- Identify columns that likely contain PII (names, emails, addresses, phone numbers, SSN, etc.).
- Output ONLY the requested structured JSON format. No conversational text.

COMMON LEGACY NAMING PATTERNS:
- cust_nm, cust_name → Customer Name
- ord_dt, order_date → Order Date
- amt, amnt → Amount
- qty → Quantity
- desc, descr → Description
- addr → Address
- ph, phn, phone → Phone Number
- em, email → Email Address
- ssn → Social Security Number (PII!)
- dob → Date of Birth (PII!)
"""

CONTEXT_USER_MESSAGE = """
Please analyze the following table and provide the semantic context dictionary.

TABLE NAME: {table_name}

--- SCHEMA BLUEPRINT ---
{schema_ddl}

--- STATISTICAL PROFILE ---
{profiling_stats}

--- MASKED SAMPLE DATA ---
{masked_sample_data}
"""

# Create the prompt template safely
context_prompt_template = None

if LANGCHAIN_AVAILABLE and ChatPromptTemplate:
    try:
        context_prompt_template = ChatPromptTemplate.from_messages([
            ("system", CONTEXT_SYSTEM_INSTRUCTIONS),
            ("user", CONTEXT_USER_MESSAGE)
        ])
    except Exception as e:
        print(f"[Prompts] WARNING: Failed to create context prompt template: {e}")


def get_context_prompt_template():
    """
    Safe getter for the context prompt template.
    Returns None if not available.
    """
    return context_prompt_template


def format_context_prompt(table_name: str, schema_ddl: str, profiling_stats: str, masked_sample_data: str) -> str:
    """
    Manually format the context prompt if template is unavailable.
    Returns a formatted string.
    """
    return f"""SYSTEM: {CONTEXT_SYSTEM_INSTRUCTIONS}

USER: {CONTEXT_USER_MESSAGE.format(
    table_name=table_name,
    schema_ddl=schema_ddl,
    profiling_stats=profiling_stats,
    masked_sample_data=masked_sample_data
)}"""