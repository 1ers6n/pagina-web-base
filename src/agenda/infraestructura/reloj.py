from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo


class RelojSistema:
    def __init__(self, zona: ZoneInfo) -> None:
        self._zona = zona

    def ahora(self) -> datetime:
        return datetime.now(self._zona)
