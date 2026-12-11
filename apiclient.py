"""Run the API client from the project root."""

from api_client.cli import main
from api_client.models import ClientError  # Compatibility for existing imports.

if __name__ == "__main__":
    raise SystemExit(main())
