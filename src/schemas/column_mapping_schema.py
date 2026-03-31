# src/schemas/column_mapping_schema.py
"""
Pydantic schemas for optimized column mapping with candidates.
"""

from typing import Optional, Literal
from pydantic import BaseModel, Field, field_validator


class ColumnMappingDecision(BaseModel):
    """Decision for a single column mapping."""
    
    source_column: str = Field(
        description="Name of the source column"
    )
    target_column: str = Field(
        description="Name of the selected target column, or 'NO_MATCH' if none suitable"
    )
    transformation_sql: str = Field(
        description="SQL transformation snippet (e.g., 'CAST(col AS INTEGER) AS target_col')"
    )
    confidence: Literal["High", "Medium", "Low"] = Field(
        description="Confidence level in this mapping"
    )
    reasoning: str = Field(
        description="Brief explanation of why this mapping was chosen"
    )
    
    @field_validator('target_column', mode='before')
    @classmethod
    def validate_target(cls, v):
        if v is None:
            return "NO_MATCH"
        return str(v).strip()
    
    @field_validator('confidence', mode='before')
    @classmethod
    def validate_confidence(cls, v):
        if v is None:
            return "Low"
        v_str = str(v).strip().lower()
        if v_str in ('high', 'h'):
            return "High"
        elif v_str in ('medium', 'med', 'm'):
            return "Medium"
        return "Low"


class OptimizedMappingOutput(BaseModel):
    """Output schema for optimized column mapping."""
    
    target_table: str = Field(
        description="Name of the target table"
    )
    overall_confidence: float = Field(
        ge=0.0, le=1.0,
        description="Overall confidence score for the mapping (0.0 to 1.0)"
    )
    column_mappings: list[ColumnMappingDecision] = Field(
        default_factory=list,
        description="List of column mapping decisions"
    )
    unmapped_columns: list[str] = Field(
        default_factory=list,
        description="Source columns that could not be mapped"
    )
    executable_sql: str = Field(
        description="Complete SELECT statement for the migration"
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="Any warnings about the mapping"
    )
    
    @field_validator('overall_confidence', mode='before')
    @classmethod
    def validate_confidence(cls, v):
        try:
            score = float(v)
            return max(0.0, min(1.0, score))
        except (ValueError, TypeError):
            return 0.5
    
    @field_validator('executable_sql', mode='before')
    @classmethod
    def clean_sql(cls, v):
        if v is None:
            return "SELECT 1"
        sql = str(v).strip()
        # Remove markdown code blocks
        if sql.startswith("```"):
            lines = sql.split("\n")
            lines = [l for l in lines if not l.strip().startswith("```")]
            sql = "\n".join(lines)
        return sql.strip() or "SELECT 1"