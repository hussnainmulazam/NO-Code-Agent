import os
import sys

PLACEHOLDER_SUBSTRINGS = [
    "your-",
    "your_",
    "placeholder",
    "example.co",
    "changeme",
]

REQUIRED_VARS = [
    "DATABASE_URL",
    "SUPABASE_URL",
    "SUPABASE_ANON_KEY",
]

# When in production or when connection features are enabled
OAUTH_VARS = [
    "GOOGLE_CLIENT_ID",
    "GOOGLE_CLIENT_SECRET",
]


def is_placeholder(val: str) -> bool:
    low = val.lower().strip()
    if not low:
        return True
    return any(p in low for p in PLACEHOLDER_SUBSTRINGS)


def validate_environment(strict_oauth: bool = False) -> list[str]:
    """Validate that required environment variables are set and not placeholders."""
    errors = []
    app_env = os.getenv("APP_ENV", "development").lower()

    for var in REQUIRED_VARS:
        val = os.getenv(var, "").strip()
        if not val:
            errors.append(f"Missing required environment variable: {var}")
        elif is_placeholder(val):
            errors.append(f"Environment variable '{var}' is still a placeholder: '{val}'")

    # In production or if explicitly requested, check OAuth vars
    check_oauth = strict_oauth or app_env == "production"
    for var in OAUTH_VARS:
        val = os.getenv(var, "").strip()
        if check_oauth:
            if not val:
                errors.append(f"Missing required OAuth variable: {var}")
            elif is_placeholder(val):
                errors.append(f"OAuth variable '{var}' is still a placeholder.")
        else:
            # In dev/test, if provided, it shouldn't be an obvious placeholder
            if val and is_placeholder(val):
                errors.append(f"OAuth variable '{var}' is set to a placeholder: '{val}'")

    return errors
