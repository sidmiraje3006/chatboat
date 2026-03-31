# chatbot.py
# Natural language -> SQL -> query results -> refined answer

from pathlib import Path
from typing import Optional, Tuple

import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, inspect, text

from langchain_anthropic import ChatAnthropic
from langchain_core.prompts import ChatPromptTemplate

from src.config.settings import config


# -----------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------
def normalize_sqlite_uri(db_uri: str) -> str:
    """
    Convert relative SQLite URI to an absolute path so it works reliably
    regardless of the current working directory.
    Example:
        sqlite:///data/northwind.sqlite
    """
    if not db_uri.startswith("sqlite:///"):
        return db_uri

    raw_path = db_uri.replace("sqlite:///", "", 1)
    path_obj = Path(raw_path)

    if path_obj.is_absolute():
        return db_uri

    abs_path = (Path(__file__).resolve().parent / path_obj).resolve()
    return f"sqlite:///{abs_path}"


def extract_schema(db_uri: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Extract a human-readable schema from the database for the LLM prompt.
    Returns:
        (schema_text, error_message)
    """
    try:
        normalized_uri = normalize_sqlite_uri(db_uri)
        engine = create_engine(normalized_uri)
        inspector = inspect(engine)

        tables = inspector.get_table_names()
        if not tables:
            engine.dispose()
            return None, "No tables found in the selected database."

        schema_chunks = []
        for table_name in tables:
            columns = inspector.get_columns(table_name)

            if not columns:
                schema_chunks.append(f"Table: {table_name}\nColumns: None")
                continue

            column_defs = []
            for col in columns:
                col_name = col.get("name", "unknown_column")
                col_type = str(col.get("type", "unknown_type"))
                nullable = col.get("nullable", True)
                column_defs.append(
                    f"{col_name} ({col_type}, {'NULL' if nullable else 'NOT NULL'})"
                )

            schema_chunks.append(
                f"Table: {table_name}\nColumns: {', '.join(column_defs)}"
            )

        engine.dispose()
        return "\n\n".join(schema_chunks), None

    except Exception as e:
        return None, str(e)


def clean_sql_response(response_content) -> str:
    """
    Normalize model output into plain SQL text.
    Removes markdown fences, prefixes like 'SQL:', and keeps only the first statement.
    """
    if response_content is None:
        return ""

    sql = str(response_content).strip()

    if sql.startswith("```sql"):
        sql = sql[len("```sql"):].strip()
    elif sql.startswith("```"):
        sql = sql[len("```"):].strip()

    if sql.endswith("```"):
        sql = sql[:-3].strip()

    prefixes = ["sql:", "query:", "answer:"]
    lowered = sql.lower()
    for prefix in prefixes:
        if lowered.startswith(prefix):
            sql = sql[len(prefix):].strip()
            break

    if ";" in sql:
        parts = [part.strip() for part in sql.split(";") if part.strip()]
        if parts:
            sql = parts[0]

    return sql.strip()


def is_safe_read_only_sql(sql: str) -> bool:
    """Allow only SELECT / WITH queries."""
    normalized = sql.strip().lower()
    return normalized.startswith("select") or normalized.startswith("with")


import re

def maybe_apply_limit(sql: str, row_limit: int = 200) -> str:
    """
    Adds LIMIT if one is not present, to keep sidebar results manageable.
    """
    normalized = sql.lower()

    # If SQL already contains a LIMIT clause anywhere (even with newline/leading spaces), keep it.
    if re.search(r"\blimit\b", normalized):
        return sql

    return f"{sql.rstrip(';')} LIMIT {row_limit}"


def run_query(db_uri: str, sql: str) -> Tuple[Optional[pd.DataFrame], Optional[str]]:
    """Execute SQL and return DataFrame."""
    try:
        normalized_uri = normalize_sqlite_uri(db_uri)
        engine = create_engine(normalized_uri)

        try:
            with engine.connect() as conn:
                result = conn.execute(text(sql))
                rows = result.fetchall()
                columns = list(result.keys())
        finally:
            engine.dispose()

        df = pd.DataFrame(rows, columns=columns)
        return df, None

    except Exception as e:
        return None, str(e)


def summarize_results_with_llm(llm, user_query: str, df: pd.DataFrame) -> str:
    """Turn raw SQL result rows into a concise natural-language answer."""
    preview_df = df.head(50)
    results_text = preview_df.to_string(index=False)

    refine_prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            "You summarize SQL query results clearly and concisely for business users."
        ),
        (
            "user",
            "User question: {query}\n\n"
            "SQL results:\n{results}\n\n"
            "Provide a concise natural-language answer."
        ),
    ])

    refine_chain = refine_prompt | llm
    refined_response = refine_chain.invoke({
        "query": user_query,
        "results": results_text
    })

    return str(refined_response.content).strip()


# -----------------------------------------------------------------------------
# Main chatbot renderer
# -----------------------------------------------------------------------------
def render_chatbot():
    # Initialize session state
    if "chatbot_history" not in st.session_state:
        st.session_state.chatbot_history = []

    st.sidebar.header("🤖 Database Chatbot")
    st.sidebar.markdown("Ask questions in natural language about the database.")

    # Validate API key early
    if not getattr(config, "ANTHROPIC_API_KEY", None):
        st.sidebar.error(
            "Anthropic API key is missing. Please set ANTHROPIC_API_KEY in your config/.env."
        )
        return

    db_uri = st.sidebar.selectbox(
        "Select Database",
        [
            "sqlite:///data/northwind.sqlite",
            "sqlite:///data/modern_northwind_dw.sqlite"
        ],
        help="Choose the database to query"
    )

    # Use form for more stable sidebar interaction
    with st.sidebar.form("chatbot_form", clear_on_submit=False):
        user_query = st.text_input(
            "Enter your question:",
            placeholder="e.g., Show me all customers from New York"
        )
        ask_clicked = st.form_submit_button("Ask", type="primary")

    if ask_clicked:
        if not user_query.strip():
            st.sidebar.error("Please enter a question.")
        else:
            with st.spinner("Generating SQL and fetching results..."):
                try:
                    # Step 1: Extract schema
                    schema_text, schema_error = extract_schema(db_uri)
                    if schema_error:
                        st.sidebar.error(f"Could not load schema: {schema_error}")
                        return

                    # Step 2: Initialize LLM
                    st.sidebar.write("API key loaded:", bool(getattr(config, "ANTHROPIC_API_KEY", None)))
                    try:
                        llm = ChatAnthropic(
                        api_key=config.ANTHROPIC_API_KEY,
                        model_name="claude-opus-4-5",
                        base_url=config.ANTHROPIC_API_BASE,
                        max_tokens=8192,
                        temperature=0
                    )
                    except Exception as e:
                        st.sidebar.error(f"LLM initialization failed: {e}")
                        return

                    # Step 3: Generate SQL
                    sql_prompt = ChatPromptTemplate.from_messages([
                        (
                            "system",
                            "You are a SQL expert.\n"
                            "Generate exactly one read-only SQL query.\n"
                            "Rules:\n"
                            "- Only return SQL\n"
                            "- Only generate SELECT or WITH queries\n"
                            "- Prefer a LIMIT unless the user explicitly requests all rows\n"
                            "- Use only the tables and columns from this schema:\n{schema}"
                        ),
                        (
                            "user",
                            "Question: {query}\n\n"
                            "Return only the SQL statement."
                        )
                    ])

                    sql_chain = sql_prompt | llm
                    try:
                        sql_response = sql_chain.invoke({
                            "schema": schema_text,
                            "query": user_query
                        })
                    except Exception as e:
                        st.sidebar.error(f"LLM query generation failed: {e}")
                        return

                    generated_sql = clean_sql_response(sql_response.content)

                    if not generated_sql:
                        st.sidebar.error("The model did not return a valid SQL query.")
                        return

                    if not is_safe_read_only_sql(generated_sql):
                        st.sidebar.error("Generated SQL is not a safe read-only query.")
                        st.sidebar.code(generated_sql, language="sql")
                        return

                    generated_sql = maybe_apply_limit(generated_sql, row_limit=200)

                    st.sidebar.subheader("🔍 Generated SQL")
                    st.sidebar.code(generated_sql, language="sql")

                    # Step 4: Execute SQL
                    df, query_error = run_query(db_uri, generated_sql)
                    if query_error:
                        st.sidebar.error(f"Database query failed: {query_error}")
                        return

                    if df is None:
                        st.sidebar.error("Query returned no usable result.")
                        return

                    st.sidebar.subheader("📊 Raw Results")
                    st.sidebar.dataframe(df, use_container_width=True)

                    # Step 5: Summarize results
                    if df.empty:
                        refined_text = "No results found for your question."
                        st.sidebar.warning(refined_text)
                    else:
                        try:
                            refined_text = summarize_results_with_llm(llm, user_query, df)
                        except Exception as e:
                            st.sidebar.error(f"LLM summary generation failed: {e}")
                            refined_text = "(Unable to summarize results due to LLM error.)"

                        st.sidebar.subheader("💬 Refined Answer")
                        st.sidebar.info(refined_text)

                    # Step 6: Save to history
                    st.session_state.chatbot_history.append({
                        "query": user_query,
                        "sql": generated_sql,
                        "results_count": int(len(df)),
                        "answer": refined_text
                    })

                except Exception as e:
                    st.sidebar.error(f"Error while processing chatbot request: {str(e)}")

    # History
    st.sidebar.divider()
    st.sidebar.subheader("📜 Chat History")

    if st.session_state.chatbot_history:
        if st.sidebar.button("Clear History", key="clear_history"):
            st.session_state.chatbot_history = []
            st.rerun()

        for idx, chat in enumerate(st.session_state.chatbot_history, start=1):
            title = chat["query"][:50] + ("..." if len(chat["query"]) > 50 else "")
            with st.sidebar.expander(f"Q{idx}: {title}"):
                st.write("**Question:**", chat["query"])
                st.write("**SQL:**")
                st.code(chat["sql"], language="sql")
                st.write("**Rows returned:**", chat["results_count"])
                st.write("**Answer:**", chat["answer"])
    else:
        st.sidebar.info("No chat history yet. Ask a question to get started!")
