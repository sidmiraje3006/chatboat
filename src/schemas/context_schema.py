# src/schemas/context_schema.py
from typing import Optional
from pydantic import BaseModel, Field, field_validator


class ColumnDefinition(BaseModel):
    """The semantic definition of a single database column."""
    
    column_name: str = Field(
        description="The exact, case-sensitive name of the column from the source database."
    )
    semantic_meaning: str = Field(
        default="Unknown",
        description="A plain-English business definition of what this column represents (e.g., 'Customer Email Address')."
    )
    inferred_domain: str = Field(
        default="Unknown",
        description="The logical data domain (e.g., Currency, Timestamp, PII, Boolean)."
    )
    is_nullable: Optional[bool] = Field(
        default=None,
        description="Whether the column allows NULL values."
    )
    is_pii: Optional[bool] = Field(
        default=False,
        description="Whether the column contains personally identifiable information."
    )
    
    @field_validator('column_name', mode='before')
    @classmethod
    def validate_column_name(cls, v):
        """Ensure column_name is a non-empty string."""
        if v is None:
            return "unknown_column"
        return str(v).strip() or "unknown_column"
    
    @field_validator('semantic_meaning', 'inferred_domain', mode='before')
    @classmethod
    def validate_string_fields(cls, v):
        """Ensure string fields have safe defaults."""
        if v is None:
            return "Unknown"
        return str(v).strip() or "Unknown"


class TableContextOutput(BaseModel):
    """The final JSON payload output by the Context Agent."""
    
    table_name: str = Field(
        description="The name of the source table being analyzed."
    )
    business_purpose: str = Field(
        default="Unknown purpose",
        description="A one-sentence summary of what this entire table represents to the business."
    )
    columns: list[ColumnDefinition] = Field(
        default_factory=list,
        description="A comprehensive list defining every column found in the table."
    )
    
    @field_validator('table_name', mode='before')
    @classmethod
    def validate_table_name(cls, v):
        """Ensure table_name is a non-empty string."""
        if v is None:
            return "unknown_table"
        return str(v).strip() or "unknown_table"
    
    @field_validator('business_purpose', mode='before')
    @classmethod
    def validate_business_purpose(cls, v):
        """Ensure business_purpose has a safe default."""
        if v is None:
            return "Unknown purpose"
        return str(v).strip() or "Unknown purpose"
    
    @field_validator('columns', mode='before')
    @classmethod
    def validate_columns(cls, v):
        """Ensure columns is always a list."""
        if v is None:
            return []
        if not isinstance(v, list):
            return []
        return v
    
    def get_column_names(self) -> list[str]:
        """Helper to get list of column names."""
        return [col.column_name for col in self.columns]
    
    def get_pii_columns(self) -> list[str]:
        """Helper to get columns marked as PII."""
        return [col.column_name for col in self.columns if col.is_pii]