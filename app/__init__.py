"""Changelog Analyzer application package."""

from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def load_project_environment() -> bool:
    """Load the project-root .env into os.environ before application imports continue."""

    return load_dotenv(
        dotenv_path=PROJECT_ROOT / ".env",
        override=False,
    )


load_project_environment()

__all__ = ["__version__"]

__version__ = "0.1.0"
