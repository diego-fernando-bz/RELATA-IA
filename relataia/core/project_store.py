from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Protocol

from .models import Project, Scene, new_id, utc_now_iso

SCHEMA_VERSION = 1

MIGRATION_1_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS projects (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL CHECK (length(trim(name)) > 0),
        idea TEXT NOT NULL DEFAULT '',
        style TEXT NOT NULL DEFAULT 'Documental cinematográfico',
        duration_seconds INTEGER NOT NULL DEFAULT 45 CHECK (duration_seconds > 0),
        aspect_ratio TEXT NOT NULL DEFAULT '9:16',
        language TEXT NOT NULL DEFAULT 'es',
        voice_id TEXT NOT NULL DEFAULT 'mock-narrator',
        status TEXT NOT NULL DEFAULT 'borrador',
        output_path TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS scenes (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        scene_order INTEGER NOT NULL CHECK (scene_order >= 1),
        title TEXT NOT NULL CHECK (length(trim(title)) > 0),
        narration TEXT NOT NULL DEFAULT '',
        image_prompt TEXT NOT NULL DEFAULT '',
        duration_seconds REAL NOT NULL DEFAULT 4.0 CHECK (duration_seconds >= 0),
        image_path TEXT,
        audio_path TEXT,
        subtitles TEXT NOT NULL DEFAULT '',
        transition TEXT NOT NULL DEFAULT 'Fundido',
        music_volume REAL NOT NULL DEFAULT 0.18 CHECK (music_volume >= 0),
        FOREIGN KEY (project_id) REFERENCES projects(id)
            ON DELETE CASCADE
            ON UPDATE CASCADE,
        UNIQUE (project_id, scene_order)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_scenes_project_id ON scenes(project_id)",
    "CREATE INDEX IF NOT EXISTS idx_scenes_project_order ON scenes(project_id, scene_order)",
    "CREATE INDEX IF NOT EXISTS idx_projects_updated_at ON projects(updated_at)",
    "CREATE INDEX IF NOT EXISTS idx_projects_status ON projects(status)",
)


class ProjectStore(Protocol):
    """Contrato de persistencia independiente de la UI."""

    def list_projects(self) -> list[Project]: ...

    def get_project(self, project_id: str) -> Project | None: ...

    def save_project(self, project: Project) -> None: ...

    def delete_project(self, project_id: str) -> None: ...


class InMemoryProjectStore:
    """Implementación temporal con datos simulados para pruebas."""

    def __init__(self) -> None:
        self._projects: dict[str, Project] = {}

    def list_projects(self) -> list[Project]:
        return sorted(
            self._projects.values(),
            key=lambda project: project.updated_at,
            reverse=True,
        )

    def get_project(self, project_id: str) -> Project | None:
        return self._projects.get(project_id)

    def save_project(self, project: Project) -> None:
        project.touch()
        self._projects[project.id] = project

    def delete_project(self, project_id: str) -> None:
        self._projects.pop(project_id, None)

    def seed(self, projects: list[Project]) -> None:
        for project in projects:
            self._projects[project.id] = project


class ProjectStoreError(RuntimeError):
    """Error base de persistencia."""


class SQLiteProjectStoreError(ProjectStoreError):
    """Error de persistencia SQLite con contexto seguro."""


class SQLiteProjectStore:
    """Implementación SQLite compatible con ProjectStore.

    - `data/relataia.db` por defecto cuando se pasa esa ruta desde la app.
    - `PRAGMA foreign_keys = ON` en cada conexión.
    - Conexiones cerradas siempre.
    - Transacciones por operación.
    - `projects` y `scenes` separadas.
    - `ON DELETE CASCADE`.
    - `schema_migrations` + `PRAGMA user_version`.
    """

    def __init__(self, db_path: str | Path, *, busy_timeout_seconds: float = 5.0) -> None:
        self.db_path = Path(db_path).expanduser().resolve()
        self.busy_timeout_seconds = max(0.0, float(busy_timeout_seconds))
        self._closed = False

        try:
            self._was_new_database = (not self.db_path.exists()) or self.db_path.stat().st_size == 0
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self._initialize_schema()
        except sqlite3.Error as exc:
            raise SQLiteProjectStoreError(f"No se pudo inicializar SQLite en {self.db_path}: {exc}") from exc
        except OSError as exc:
            raise SQLiteProjectStoreError(f"No se pudo preparar la carpeta de la base de datos: {exc}") from exc

    # ------------------------------------------------------------------
    # API pública compatible con ProjectStore
    # ------------------------------------------------------------------

    def list_projects(self) -> list[Project]:
        with self._connection() as conn:
            rows = conn.execute(
                """
                SELECT * FROM projects
                ORDER BY updated_at DESC, name COLLATE NOCASE ASC, id ASC
                """
            ).fetchall()
            projects: list[Project] = []
            for row in rows:
                scenes = self._scenes_for_project(conn, row["id"])
                projects.append(self._row_to_project(row, scenes))
            return projects

    def get_project(self, project_id: str) -> Project | None:
        with self._connection() as conn:
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
            if row is None:
                return None
            scenes = self._scenes_for_project(conn, project_id)
            return self._row_to_project(row, scenes)

    def save_project(self, project: Project) -> None:
        with self._connection() as conn:
            self._save_project(conn, project)

    def delete_project(self, project_id: str) -> None:
        with self._connection() as conn:
            conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))

    # ------------------------------------------------------------------
    # Compatibilidad con InMemoryProjectStore y arranque
    # ------------------------------------------------------------------

    def seed(self, projects: list[Project]) -> None:
        """Inserta o actualiza proyectos sin duplicar IDs."""
        with self._connection() as conn:
            for project in projects:
                self._save_project(conn, project)

    def seed_if_empty(self, projects: list[Project], *, only_if_new: bool = False) -> bool:
        """Semilla de proyectos solo si la tabla está vacía.

        `only_if_new=True` además exige instalación inicial. Así no se
        re-siembra si el usuario borró todos sus proyectos en una instalación
        existente.
        """
        if only_if_new and not self._was_new_database:
            return False

        with self._connection() as conn:
            count = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
            if count != 0:
                return False
            for project in projects:
                self._save_project(conn, project)
            return True

    @property
    def is_new_database(self) -> bool:
        return self._was_new_database

    @property
    def schema_version(self) -> int:
        return self.get_schema_version()

    def get_schema_version(self) -> int:
        with self._connection() as conn:
            row = conn.execute("PRAGMA user_version").fetchone()
            return int(row[0]) if row else 0

    def close(self) -> None:
        """Marca el store como cerrado. No deja conexiones abiertas."""
        self._closed = True

    def __enter__(self) -> "SQLiteProjectStore":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    # ------------------------------------------------------------------
    # Conexiones y transacciones
    # ------------------------------------------------------------------

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        if self._closed:
            raise SQLiteProjectStoreError("SQLiteProjectStore está cerrado.")

        try:
            conn = sqlite3.connect(
                self.db_path,
                timeout=self.busy_timeout_seconds,
                check_same_thread=False,
                isolation_level="",
            )
        except sqlite3.Error as exc:
            raise SQLiteProjectStoreError(f"No se pudo abrir {self.db_path}: {exc}") from exc

        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute(f"PRAGMA busy_timeout = {int(self.busy_timeout_seconds * 1000)}")
            conn.execute("PRAGMA synchronous = NORMAL")
            yield conn
            conn.commit()
        except sqlite3.Error as exc:
            conn.rollback()
            raise SQLiteProjectStoreError(f"Error SQLite en {self.db_path}: {exc}") from exc
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _initialize_schema(self) -> None:
        with self._connection() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    applied_at TEXT NOT NULL
                )
                """
            )
            self._apply_migrations(conn)

    def _apply_migrations(self, conn: sqlite3.Connection) -> None:
        current_version = conn.execute(
            "SELECT COALESCE(MAX(version), 0) FROM schema_migrations"
        ).fetchone()[0]

        if current_version < 1:
            for statement in MIGRATION_1_STATEMENTS:
                conn.execute(statement)
            conn.execute(
                "INSERT INTO schema_migrations(version, name, applied_at) VALUES (?, ?, ?)",
                (1, "create_projects_and_scenes", utc_now_iso()),
            )
            current_version = 1

        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    # ------------------------------------------------------------------
    # Mapeo dataclass <-> SQLite
    # ------------------------------------------------------------------

    def _save_project(self, conn: sqlite3.Connection, project: Project) -> None:
        project.touch()

        conn.execute(
            """
            INSERT INTO projects (
                id, name, idea, style, duration_seconds, aspect_ratio, language,
                voice_id, status, output_path, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name = excluded.name,
                idea = excluded.idea,
                style = excluded.style,
                duration_seconds = excluded.duration_seconds,
                aspect_ratio = excluded.aspect_ratio,
                language = excluded.language,
                voice_id = excluded.voice_id,
                status = excluded.status,
                output_path = excluded.output_path,
                created_at = excluded.created_at,
                updated_at = excluded.updated_at
            """,
            (
                project.id,
                project.name,
                project.idea,
                project.style,
                int(project.duration_seconds),
                project.aspect_ratio,
                project.language,
                project.voice_id,
                project.status,
                project.output_path,
                project.created_at,
                project.updated_at,
            ),
        )

        conn.execute("DELETE FROM scenes WHERE project_id = ?", (project.id,))
        for scene in project.scenes:
            self._insert_scene(conn, project.id, scene)

        self._save_subtitles(conn, project.id, project.scenes)

    def _insert_scene(self, conn: sqlite3.Connection, project_id: str, scene: Scene) -> None:
        conn.execute(
            """
            INSERT INTO scenes (
                id, project_id, scene_order, title, narration, image_prompt,
                duration_seconds, image_path, audio_path, subtitles,
                transition, music_volume
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                scene.id,
                project_id,
                int(scene.order),
                scene.title,
                scene.narration,
                scene.image_prompt,
                float(scene.duration_seconds),
                scene.image_path,
                scene.audio_path,
                scene.subtitles,
                scene.transition,
                float(scene.music_volume),
            ),
        )

    def _scenes_for_project(self, conn: sqlite3.Connection, project_id: str) -> list[Scene]:
        rows = conn.execute(
            """
            SELECT * FROM scenes
            WHERE project_id = ?
            ORDER BY scene_order ASC, id ASC
            """,
            (project_id,),
        ).fetchall()
        return [self._row_to_scene(row) for row in rows]

    def _row_to_project(self, row: sqlite3.Row, scenes: list[Scene]) -> Project:
        return Project(
            id=row["id"],
            name=row["name"],
            idea=row["idea"],
            style=row["style"],
            duration_seconds=int(row["duration_seconds"]),
            aspect_ratio=row["aspect_ratio"],
            language=row["language"],
            voice_id=row["voice_id"],
            scenes=scenes,
            status=row["status"],
            output_path=row["output_path"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def _row_to_scene(self, row: sqlite3.Row) -> Scene:
        return Scene(
            id=row["id"],
            order=int(row["scene_order"]),
            title=row["title"],
            narration=row["narration"],
            image_prompt=row["image_prompt"],
            duration_seconds=float(row["duration_seconds"]),
            image_path=row["image_path"],
            audio_path=row["audio_path"],
            subtitles=row["subtitles"],
            transition=row["transition"],
            music_volume=float(row["music_volume"]),
        )

    def _save_subtitles(
        self,
        conn: sqlite3.Connection,
        project_id: str,
        scenes: list[Scene],
    ) -> None:
        """Guarda los subtítulos de todas las escenas de un proyecto.

        Los subtítulos se almacenan como JSON en el campo scene.subtitles.
        """
        for scene in scenes:
            if not scene.subtitles:
                continue
            conn.execute(
                "UPDATE scenes SET subtitles = ? WHERE id = ?",
                (scene.subtitles, scene.id),
            )

    def _subtitles_for_scene(
        self, conn: sqlite3.Connection, scene_id: str
    ) -> list[dict]:
        """Obtiene todas las entradas de subtítulo de una escena."""
        row = conn.execute(
            "SELECT subtitles FROM scenes WHERE id = ?",
            (scene_id,),
        ).fetchone()
        if row is None or not row["subtitles"]:
            return []
        import json

        try:
            return json.loads(row["subtitles"])
        except (json.JSONDecodeError, ValueError):
            return []

    def _subtitles_for_project(
        self, conn: sqlite3.Connection, project_id: str
    ) -> list[dict]:
        """Obtiene todas las entradas de subtítulo de un proyecto."""
        rows = conn.execute(
            """
            SELECT id, subtitles FROM scenes
            WHERE project_id = ?
            ORDER BY scene_order ASC, id ASC
            """,
            (project_id,),
        ).fetchall()
        import json

        result = []
        for row in rows:
            if row["subtitles"]:
                try:
                    entries = json.loads(row["subtitles"])
                    for entry in entries:
                        entry["scene_id"] = row["id"]
                        result.append(entry)
                except (json.JSONDecodeError, ValueError):
                    continue
        return result

    # ------------------------------------------------------------------
    # API pública de subtítulos
    # ------------------------------------------------------------------

    def get_subtitles_for_scene(
        self, project_id: str, scene_id: str
    ) -> list[dict]:
        """Obtiene todas las entradas de subtítulo de una escena específica."""
        with self._connection() as conn:
            return self._subtitles_for_scene(conn, scene_id)

    def get_subtitles_for_project(
        self, project_id: str
    ) -> list[dict]:
        """Obtiene todas las entradas de subtítulo de un proyecto."""
        with self._connection() as conn:
            return self._subtitles_for_project(conn, project_id)

    def save_subtitles(
        self,
        project_id: str,
        scenes: list[Scene],
    ) -> None:
        """Guarda las subtítulos de todas las escenas de un proyecto."""
        with self._connection() as conn:
            self._save_subtitles(conn, project_id, scenes)
