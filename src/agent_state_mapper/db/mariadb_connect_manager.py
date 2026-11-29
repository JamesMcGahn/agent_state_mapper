from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pymysql
from pymysql.cursors import Cursor

from .db_connect import DBConnect
from ..errors.db import DBConnectionError

if TYPE_CHECKING:
    from ..cli import CLI
    from ..models.db import DBSettings


class MariaDBConnectionManager(DBConnect[Cursor]):
    def __init__(self, cli: CLI):
        super().__init__(cli)
        self.connection = None

    def connect(self, settings: DBSettings) -> None:
        if self.connection is not None:
            raise RuntimeError("MariaDB connection is already open.")

        try:
            self.connection = pymysql.connect(
                host=settings.server,
                database=settings.database,
                user=settings.user_name,
                password=settings.password,
                port=3306,
                charset="utf8mb4",
                connect_timeout=20,
            )
        except pymysql.MySQLError as e:
            message = f"Could not connect to MariaDB at {settings.server}."
            self._cli.print_error(message)
            raise DBConnectionError(message) from e

    def execute_query(
        self,
        query: str,
        params: tuple[Any, ...] | None = None,
    ) -> Cursor:
        if self.connection is None:
            raise RuntimeError("MariaDB connection is not open.")

        cursor = self.connection.cursor()
        try:
            cursor.execute(query, params)
        except Exception:
            cursor.close()
            raise

        return cursor

    def fetch_all(
        self,
        query: str,
        params: tuple[Any, ...] | None = None,
    ) -> list[tuple[Any, ...]]:
        cursor = self.execute_query(query, params)
        try:
            return [tuple(row) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def fetch_one(
        self,
        query: str,
        params: tuple[Any, ...] | None = None,
    ) -> tuple[Any, ...] | None:
        cursor = self.execute_query(query, params)
        try:
            row = cursor.fetchone()
            return tuple(row) if row is not None else None
        finally:
            cursor.close()

    def disconnect(self) -> None:
        if self.connection is not None:
            self.connection.close()
            self.connection = None
