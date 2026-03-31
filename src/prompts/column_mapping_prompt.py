# src/prompts/column_mapping_prompt.py
"""
Optimized prompt for column mapping using pre-filtered candidates.
Instead of comparing all columns, LLM only picks from top 3 candidates per column.
"""

try:
    from langchain_core.prompts import ChatPromptTemplate
    LANGCHAIN_AVAILABLE = True
except ImportError:
    LANGCHAIN_AVAILABLE = False
    ChatPromptTemplate = None


COLUMN_MAPPING_SYSTEM_PROMPT = """You are a Senior Data Engineer specializing in database migrations.

Your task is to select the BEST target column match for each source column from the provided candidates.

EVALUATION CRITERIA:
1. Semantic match - Does the meaning align?
2. Name similarity - Are the names related?
3. Data type compatibility - Can the data be safely cast?

FOR EACH SOURCE COLUMN:
- Review the 3 candidate target columns provided
- Pick the BEST match
- If NONE are suitable, output "NO_MATCH"
- Provide the SQL transformation needed (e.g., CAST, direct copy)

OUTPUT RULES:
- For each mapping, provide confidence: "High", "Medium", or "Low"
- Include transformation SQL (e.g., `source_col AS target_col` or `CAST(source_col AS INTEGER) AS target_col`)
- Explain your reasoning briefly

IMPORTANT:
- Some source columns may have been AUTO-MATCHED (exact name match). These are provided for context but don't need evaluation.
- Focus on the columns that need your decision.
"""


COLUMN_MAPPING_USER_PROMPT = """Generate column mappings for migrating from source to target table.

TARGET TABLE: {target_table}
TARGET DIALECT: {target_dialect}

=== AUTO-MATCHED COLUMNS (No decision needed) ===
{auto_matched_columns}

=== COLUMNS NEEDING YOUR DECISION ===
For each source column below, pick the best target from the 3 candidates:

{columns_with_candidates}

=== FULL TARGET SCHEMA (For reference) ===
{target_schema}

Generate the column mappings and final SELECT statement.
"""


# Create prompt template
column_mapping_prompt_template = None

if LANGCHAIN_AVAILABLE and ChatPromptTemplate:
    try:
        column_mapping_prompt_template = ChatPromptTemplate.from_messages([
            ("system", COLUMN_MAPPING_SYSTEM_PROMPT),
            ("user", COLUMN_MAPPING_USER_PROMPT)
        ])
    except Exception as e:
        print(f"[ColumnMappingPrompt] WARNING: Failed to create template: {e}")


def format_auto_matched_columns(auto_matches: list[dict]) -> str:
    """Format auto-matched columns for the prompt."""
    if not auto_matches:
        return "None - all columns need evaluation."
    
    lines = []
    for match in auto_matches:
        lines.append(f"✓ {match['source']} → {match['target']} (exact match)")
    
    return "\n".join(lines)


def format_columns_with_candidates(columns_with_candidates: list[dict]) -> str:
    """Format columns that need LLM decision."""
    if not columns_with_candidates:
        return "None - all columns were auto-matched."
    
    lines = []
    for i, col in enumerate(columns_with_candidates, 1):
        lines.append(f"""
--- Source Column {i} ---
Name: {col['source_column']}
Type: {col['source_type']}
Meaning: {col['source_meaning']}

Candidates (pick best or NO_MATCH):
  1. {col['candidates'][0]['name']} ({col['candidates'][0]['type']}) - similarity: {col['candidates'][0]['similarity']:.0%}
  2. {col['candidates'][1]['name']} ({col['candidates'][1]['type']}) - similarity: {col['candidates'][1]['similarity']:.0%}
  3. {col['candidates'][2]['name']} ({col['candidates'][2]['type']}) - similarity: {col['candidates'][2]['similarity']:.0%}
""")
    
    return "\n".join(lines)