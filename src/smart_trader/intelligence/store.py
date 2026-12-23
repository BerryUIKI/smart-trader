"""SQLite store for generated intelligence reports (daily briefs and trade reviews)."""
from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS intelligence_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at REAL NOT NULL,
    generated_at TEXT NOT NULL,
    kind TEXT NOT NULL,
    mode TEXT NOT NULL,
    model TEXT,
    path TEXT,
    content_md TEXT NOT NULL,
    context TEXT NOT NULL,
    metrics TEXT NOT NULL,
    suggestions TEXT NOT NULL,
    llm_error TEXT
);
CREATE INDEX IF NOT EXISTS idx_intelligence_reports_kind_created
    ON intelligence_reports(kind, created_at);
"""


def _loads(text, default):
    if not text:
        return default
    try:
        value = json.loads(text)
    except ValueError:
        return default
    return value if isinstance(value, type(default)) else default


class IntelligenceStore:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        if str(self.path.parent) not in ("", "."):
            self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.path, timeout=10.0)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def record(
        self,
        *,
        kind: str,
        generated_at: str,
        mode: str,
        content_md: str,
        context: dict,
        metrics: dict | None = None,
        suggestions: list[str] | None = None,
        model: str | None = None,
        path: str | None = None,
        llm_error: str | None = None,
        now: float | None = None,
    ) -> dict:
        created_at = time.time() if now is None else now
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO intelligence_reports (
                    created_at, generated_at, kind, mode, model, path, content_md,
                    context, metrics, suggestions, llm_error
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    created_at, generated_at, kind, mode, model, path, content_md,
                    json.dumps(context or {}, ensure_ascii=False, default=str),
                    json.dumps(metrics or {}, ensure_ascii=False, default=str),
                    json.dumps([str(item) for item in (suggestions or [])], ensure_ascii=False),
                    llm_error,
                ),
            )
            report_id = cursor.lastrowid
        report = self.get(report_id)
        if report is None:  # pragma: no cover - defensive
            raise RuntimeError("failed to read back intelligence report")
        return report

    @staticmethod
    def _row_to_dict(row, *, include_content: bool = True) -> dict:
        report = {
            "id": row[0],
            "created_at": row[1],
            "generated_at": row[2],
            "kind": row[3],
            "mode": row[4],
            "model": row[5],
            "path": row[6],
            "context": _loads(row[8], {}),
            "metrics": _loads(row[9], {}),
            "suggestions": _loads(row[10], []),
            "llm_error": row[11],
        }
        if include_content:
            report["content_md"] = row[7]
        else:
            report["content_length"] = len(row[7] or "")
        return report

    _COLUMNS = (
        "id, created_at, generated_at, kind, mode, model, path, content_md, "
        "context, metrics, suggestions, llm_error"
    )

    def get(self, report_id: int) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                f"SELECT {self._COLUMNS} FROM intelligence_reports WHERE id = ?",
                (int(report_id),),
            ).fetchone()
        return None if row is None else self._row_to_dict(row)

    def list_reports(
        self, *, kind: str | None = None, limit: int = 20, include_content: bool = True,
    ) -> list[dict]:
        query = f"SELECT {self._COLUMNS} FROM intelligence_reports"
        params: list = []
        if kind:
            query += " WHERE kind = ?"
            params.append(kind)
        query += " ORDER BY created_at DESC, id DESC LIMIT ?"
        params.append(max(1, int(limit)))
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._row_to_dict(row, include_content=include_content) for row in rows]

    def latest(self, kind: str | None = None) -> dict | None:
        items = self.list_reports(kind=kind, limit=1)
        return items[0] if items else None

    def count(self, kind: str | None = None) -> int:
        with self._connect() as conn:
            if kind:
                row = conn.execute(
                    "SELECT COUNT(*) FROM intelligence_reports WHERE kind = ?", (kind,)
                ).fetchone()
            else:
                row = conn.execute("SELECT COUNT(*) FROM intelligence_reports").fetchone()
        return int(row[0] or 0)
