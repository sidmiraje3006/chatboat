# src/schemas/mapping_schema.py
from typing import Optional, Literal
from pydantic import BaseModel, Field, field_validator, model_validator


class ColumnMapping(BaseModel):
    """The exact transformation logic for a single column."""
    
    target_column: str = Field(
        description="The column name required by the target database schema."
    )
    source_column: str = Field(
        default="N/A",
        description="The matching column from the source database. Use 'N/A' if generating synthetically."
    )
    transformation_sql: str = Field(
        default="NULL",
        description="The exact SQL snippet to transform the data safely (e.g., 'CAST(ord_dt AS TIMESTAMP)')."
    )
    confidence_score: str = Field(
        default="Low",
        description="High, Medium, or Low confidence in this mapping."
    )
    column_reasoning: str = Field(
        default="No reasoning provided.",
        description="Explanation of the source data type, what it contains, and why this mapping was chosen."
    )
    
    @field_validator('target_column', mode='before')
    @classmethod
    def validate_target_column(cls, v):
        """Ensure target_column is a non-empty string."""
        if v is None:
            return "unknown_column"
        return str(v).strip() or "unknown_column"
    
    @field_validator('source_column', mode='before')
    @classmethod
    def validate_source_column(cls, v):
        """Ensure source_column has a safe default."""
        if v is None:
            return "N/A"
        return str(v).strip() or "N/A"
    
    @field_validator('confidence_score', mode='before')
    @classmethod
    def validate_confidence_score(cls, v):
        """Normalize confidence score to High/Medium/Low."""
        if v is None:
            return "Low"
        v_str = str(v).strip().lower()
        if v_str in ('high', 'h', '1', '1.0', '0.9', '0.95'):
            return "High"
        elif v_str in ('medium', 'med', 'm', '0.7', '0.75', '0.8'):
            return "Medium"
        else:
            return "Low"
    
    @field_validator('transformation_sql', mode='before')
    @classmethod
    def validate_transformation_sql(cls, v):
        """Ensure transformation_sql has a safe default."""
        if v is None:
            return "NULL"
        return str(v).strip() or "NULL"


class TableMappingOutput(BaseModel):
    """The final JSON payload output by the Mapper Agent."""
    
    target_table: str = Field(
        description="The destination table name."
    )
    confidence_score: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="A float between 0.0 and 1.0 evaluating the semantic match of this mapping."
    )
    ai_reasoning: str = Field(
        default="No reasoning provided.",
        description="A brief explanation of why this mapping was chosen and any data loss risks."
    )
    column_mappings: list[ColumnMapping] = Field(
        default_factory=list,
        description="The array of individual column transformations."
    )
    executable_script: str = Field(
        default="SELECT 1",
        description="The final, complete SQL SELECT statement ready to be executed."
    )
    
    @field_validator('target_table', mode='before')
    @classmethod
    def validate_target_table(cls, v):
        """Ensure target_table is a non-empty string."""
        if v is None:
            return "unknown_table"
        return str(v).strip() or "unknown_table"
    
    @field_validator('confidence_score', mode='before')
    @classmethod
    def validate_confidence_score(cls, v):
        """Ensure confidence_score is a valid float between 0 and 1."""
        try:
            if v is None:
                return 0.0
            score = float(v)
            return max(0.0, min(1.0, score))  # Clamp to 0-1 range
        except (ValueError, TypeError):
            return 0.0
    
    @field_validator('column_mappings', mode='before')
    @classmethod
    def validate_column_mappings(cls, v):
        """Ensure column_mappings is always a list."""
        if v is None:
            return []
        if not isinstance(v, list):
            return []
        return v
    
    @field_validator('executable_script', mode='before')
    @classmethod
    def validate_executable_script(cls, v):
        """Clean up executable script - remove markdown formatting."""
        if v is None:
            return "SELECT 1"
        script = str(v).strip()
        # Remove markdown code blocks if present
        if script.startswith("```"):
            lines = script.split("\n")
            # Remove first and last lines if they're code block markers
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            script = "\n".join(lines)
        return script.strip() or "SELECT 1"
    
    def get_high_confidence_mappings(self) -> list[ColumnMapping]:
        """Get only high confidence column mappings."""
        return [m for m in self.column_mappings if m.confidence_score == "High"]
    
    def get_unmapped_columns(self) -> list[str]:
        """Get columns that couldn't be mapped (source is N/A)."""
        return [m.target_column for m in self.column_mappings if m.source_column == "N/A"]


# --- DISCOVERY SCHEMAS ---

class DiscoveryColumnMatch(BaseModel):
    """Column mapping for discovery phase."""
    
    source_column: str = Field(
        default="",
        description="Column name in the source table."
    )
    target_column: str = Field(
        default="",
        description="Matching column name in the target table."
    )
    confidence: str = Field(
        default="Low",
        description="High, Medium, or Low confidence."
    )
    
    @field_validator('confidence', mode='before')
    @classmethod
    def validate_confidence(cls, v):
        """Normalize confidence to High/Medium/Low."""
        if v is None:
            return "Low"
        v_str = str(v).strip().lower()
        if v_str in ('high', 'h'):
            return "High"
        elif v_str in ('medium', 'med', 'm'):
            return "Medium"
        return "Low"


class DiscoveryTableMatch(BaseModel):
    """Table mapping for discovery phase."""
    
    source_table: str = Field(
        default="",
        description="Table name in the source database."
    )
    target_table: str = Field(
        default="",
        description="Matching table name in the target database."
    )
    column_mappings: list[DiscoveryColumnMatch] = Field(
        default_factory=list,
        description="The mapped columns between these two tables."
    )
    
    @field_validator('column_mappings', mode='before')
    @classmethod
    def validate_column_mappings(cls, v):
        """Ensure column_mappings is always a list."""
        if v is None:
            return []
        if not isinstance(v, list):
            return []
        return v


class DatabaseDiscoveryReport(BaseModel):
    """Full database discovery report."""
    
    table_mappings: list[DiscoveryTableMatch] = Field(
        default_factory=list,
        description="List of all matched tables across the databases."
    )
    
    @field_validator('table_mappings', mode='before')
    @classmethod
    def validate_table_mappings(cls, v):
        """Ensure table_mappings is always a list."""
        if v is None:
            return []
        if not isinstance(v, list):
            return []
        return v
    
    def get_matched_tables(self) -> list[tuple[str, str]]:
        """Get list of (source_table, target_table) tuples."""
        return [(m.source_table, m.target_table) for m in self.table_mappings]
    
    def get_table_count(self) -> int:
        """Get number of table mappings."""
        return len(self.table_mappings)