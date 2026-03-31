# src/config/settings.py
import os
from dotenv import load_dotenv

# Safely load environment variables
try:
    load_dotenv()
except Exception as e:
    print(f"[Config] Warning: Could not load .env file: {e}")

class Settings:
    """Centralized configuration manager for the AI Migration Tool."""
    
    def __init__(self):
        # 1. AI API Keys
        self.ANTHROPIC_API_KEY = self._get_env("ANTHROPIC_API_KEY", required=True)
        self.ANTHROPIC_API_BASE = self._get_env("ANTHROPIC_API_BASE", required=False, default="")
        
        # 2. Pipeline Configuration
        self.CONFIDENCE_THRESHOLD = self._get_float("CONFIDENCE_THRESHOLD", default=0.8)
        self.SAMPLE_ROW_LIMIT = self._get_int("SAMPLE_ROW_LIMIT", default=15)
        self.ALLOW_SAMPLE_DATA_TO_LLM = self._get_bool("ALLOW_SAMPLE_DATA_TO_LLM", default=True)
    
    def _get_env(self, key: str, required: bool = False, default: str = "") -> str:
        """Safely get environment variable with optional requirement check."""
        try:
            value = os.getenv(key, default)
            if value:
                value = value.strip().strip('"').strip("'")
            if required and not value:
                raise ValueError(f"Missing required environment variable: {key}")
            return value
        except Exception as e:
            if required:
                raise
            print(f"[Config] Warning: Error reading {key}: {e}")
            return default
    
    def _get_float(self, key: str, default: float) -> float:
        """Safely get float environment variable."""
        try:
            value = os.getenv(key)
            if value:
                return float(value.strip())
            return default
        except (ValueError, TypeError) as e:
            print(f"[Config] Warning: Invalid float for {key}, using default {default}: {e}")
            return default
    
    def _get_int(self, key: str, default: int) -> int:
        """Safely get integer environment variable."""
        try:
            value = os.getenv(key)
            if value:
                return int(value.strip())
            return default
        except (ValueError, TypeError) as e:
            print(f"[Config] Warning: Invalid int for {key}, using default {default}: {e}")
            return default
    
    def _get_bool(self, key: str, default: bool) -> bool:
        """Safely get boolean environment variable."""
        try:
            value = os.getenv(key)
            if value:
                return value.strip().lower() in ("true", "1", "yes")
            return default
        except Exception as e:
            print(f"[Config] Warning: Invalid bool for {key}, using default {default}: {e}")
            return default
    
    def validate(self) -> bool:
        """Validate configuration and print status."""
        print("[Config] ========== Configuration Status ==========")
        print(f"[Config] API Base: {self.ANTHROPIC_API_BASE or 'Not set (using default)'}")
        print(f"[Config] API Key: {'*' * 10}{self.ANTHROPIC_API_KEY[-4:] if self.ANTHROPIC_API_KEY else 'MISSING'}")
        print(f"[Config] Confidence Threshold: {self.CONFIDENCE_THRESHOLD}")
        print(f"[Config] Sample Row Limit: {self.SAMPLE_ROW_LIMIT}")
        print(f"[Config] Allow Sample Data to LLM: {self.ALLOW_SAMPLE_DATA_TO_LLM}")
        print("[Config] ============================================")
        return bool(self.ANTHROPIC_API_KEY)

# Initialize config safely
try:
    config = Settings()
    config.validate()
except Exception as e:
    print(f"[Config] CRITICAL ERROR: Failed to initialize settings: {e}")
    # Create a minimal config to prevent import failures
    config = None
    raise