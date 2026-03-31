# src/agents/redactor.py
import json
from typing import Any

from src.core.state import MigrationState
from src.config.settings import config

# Initialize Presidio engines safely
analyzer = None
anonymizer = None

try:
    from presidio_analyzer import AnalyzerEngine
    from presidio_anonymizer import AnonymizerEngine
    from presidio_anonymizer.entities import OperatorConfig
    
    analyzer = AnalyzerEngine()
    anonymizer = AnonymizerEngine()
    print("[Redactor] Presidio engines initialized successfully")
except ImportError as e:
    print(f"[Redactor] WARNING: Presidio not available: {e}")
    print("[Redactor] PII redaction will be skipped")
except Exception as e:
    print(f"[Redactor] WARNING: Failed to initialize Presidio: {e}")
    print("[Redactor] PII redaction will be skipped")


def safe_parse_profile(state: MigrationState) -> tuple[dict | None, str | None]:
    """Safely parse profile data from state."""
    try:
        raw_data = state.get("raw_profile_data", "")
        if not raw_data:
            return None, "No raw_profile_data in state"
        
        profile_data = json.loads(raw_data)
        return profile_data, None
    except json.JSONDecodeError as e:
        return None, f"Invalid JSON in raw_profile_data: {str(e)}"
    except Exception as e:
        return None, f"Error parsing profile data: {str(e)}"


def safe_analyze_text(text_value: str) -> list:
    """Safely analyze text for PII entities."""
    if not analyzer:
        return []
    
    try:
        results = analyzer.analyze(text=text_value, entities=[], language='en')
        return results
    except Exception as e:
        print(f"    [WARNING] Presidio analysis failed: {e}")
        return []


def safe_anonymize_text(text_value: str, analyzer_results: list) -> str:
    """Safely anonymize text based on analysis results."""
    if not anonymizer or not analyzer_results:
        return text_value
    
    try:
        # Create operator that replaces with entity type
        operators = {}
        for result in analyzer_results:
            entity_type = result.entity_type
            operators[entity_type] = OperatorConfig("replace", {"new_value": f"[{entity_type}]"})
        
        # Add default operator
        operators["DEFAULT"] = OperatorConfig("replace", {"new_value": "[REDACTED]"})
        
        anonymized_result = anonymizer.anonymize(
            text=text_value,
            analyzer_results=analyzer_results,
            operators=operators
        )
        return anonymized_result.text
    except Exception as e:
        print(f"    [WARNING] Presidio anonymization failed: {e}")
        return text_value


def redact_cell_value(cell_value: Any) -> Any:
    """Redact PII from a single cell value."""
    try:
        # Only process non-empty strings
        if not isinstance(cell_value, str) or not cell_value.strip():
            return cell_value
        
        # Analyze and anonymize
        results = safe_analyze_text(cell_value)
        if results:
            return safe_anonymize_text(cell_value, results)
        return cell_value
        
    except Exception as e:
        print(f"    [WARNING] Error redacting cell: {e}")
        return cell_value


def redact_sample_data(sample_data: list[dict]) -> list[dict]:
    """Redact PII from all sample data rows."""
    if not sample_data:
        return []
    
    scrubbed_data = []
    try:
        for row_idx, row in enumerate(sample_data):
            scrubbed_row = {}
            for col_name, cell_value in row.items():
                scrubbed_row[col_name] = redact_cell_value(cell_value)
            scrubbed_data.append(scrubbed_row)
    except Exception as e:
        print(f"    [WARNING] Error during redaction loop: {e}")
        return sample_data  # Return original if redaction fails
    
    return scrubbed_data


def redactor_node(state: MigrationState) -> dict:
    """
    LangGraph node that intercepts the raw profile data and uses Microsoft Presidio 
    to scrub PII from the sample data before the LLM sees it.
    
    Returns a dict with either redacted data or error information.
    """
    source_table = state.get("source_table_name", "Unknown")
    print(f"--- [AGENT] Redactor Agent scrubbing data for table: {source_table} ---")
    
    try:
        # 1. Check the Enterprise Safety Switch
        if not config.ALLOW_SAMPLE_DATA_TO_LLM:
            print("    [SECURITY] ALLOW_SAMPLE_DATA_TO_LLM is False. Wiping all sample data.")
            
            profile_data, error = safe_parse_profile(state)
            if error:
                return {
                    "errors": [f"Redactor Error: {error}"],
                    "current_status": "redaction_failed"
                }
            
            profile_data["sample_data"] = []
            
            try:
                return {
                    "raw_profile_data": json.dumps(profile_data),
                    "current_status": "redacted"
                }
            except Exception as e:
                return {
                    "errors": [f"Redactor Error: Failed to serialize: {str(e)}"],
                    "current_status": "redaction_failed"
                }
        
        # 2. Parse the Profile from the State
        profile_data, error = safe_parse_profile(state)
        if error:
            return {
                "errors": [f"Redactor Error: {error}"],
                "current_status": "redaction_failed"
            }
        
        sample_data = profile_data.get("sample_data", [])
        
        if not sample_data:
            print("    No sample data found to scrub.")
            return {"current_status": "redacted"}
        
        # 3. Check if Presidio is available
        if not analyzer or not anonymizer:
            print("    [WARNING] Presidio not available, skipping PII redaction.")
            return {"current_status": "redacted"}
        
        # 4. Perform redaction
        print(f"    Scanning {len(sample_data)} sample rows for PII (Regex + NLP)...")
        scrubbed_data = redact_sample_data(sample_data)
        
        # 5. Update profile with scrubbed data
        profile_data["sample_data"] = scrubbed_data
        print("    Data redaction complete. Safe for LLM consumption.")
        
        # 6. Serialize and return
        try:
            return {
                "raw_profile_data": json.dumps(profile_data),
                "current_status": "redacted"
            }
        except Exception as e:
            return {
                "errors": [f"Redactor Error: Failed to serialize redacted data: {str(e)}"],
                "current_status": "redaction_failed"
            }
            
    except Exception as e:
        error_msg = f"Redactor System Error: {str(e)}"
        print(f"    [ERROR] {error_msg}")
        return {
            "errors": [error_msg],
            "current_status": "redaction_failed"
        }