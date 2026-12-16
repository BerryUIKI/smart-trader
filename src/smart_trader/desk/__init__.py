"""Read-only trading desk: FastAPI backend and static terminal UI."""
from .app import create_app
from .config import DeskSettings, load_desk_settings
from .service import DeskService

__all__ = ["DeskService", "DeskSettings", "create_app", "load_desk_settings"]
