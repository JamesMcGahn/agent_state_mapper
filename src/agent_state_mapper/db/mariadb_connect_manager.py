from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pymysql
from pymysql.cursors import Cursor
from pymysql.err import OperationalError, MySQLError
from pymysql.constants import CR

from .db_connect import DBConnect
from ..errors.db import DBConnectionError, DBQueryError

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
        except MySQLError as e:

            message = f"{self.__class__.__name__}: Could not connect to MariaDB for {settings.server}: {e}"

            self._cli.print_error(message)
            if e.args and e.args[0] == CR.CR_CONN_HOST_ERROR:
                self._cli.print_error(
                    "If you're off-network, check your VPN connection."
                )
            raise DBConnectionError(message) from e

        except Exception as e:
            self._cli.print_error(f"{self.__class__.__name__}: Error - {e}")
            raise

    def clean_up_cursor(self, cursor: Cursor) -> None:
        if cursor:
            cursor.close()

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
        except (OperationalError, MySQLError) as e:
            self._cli.print_error(f"{self.__class__.__name__}: Error {e}")
            self.clean_up_cursor(cursor)
            raise DBQueryError from e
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
        except (OperationalError, MySQLError) as e:
            self._cli.print_error(f"{self.__class__.__name__}: Error {e}")
            raise DBQueryError from e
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
        except (OperationalError, MySQLError) as e:
            self._cli.print_error(f"{self.__class__.__name__}: Error {e}")
            raise DBQueryError from e
        finally:
            cursor.close()

    def disconnect(self) -> None:
        if self.connection is not None:
            self.connection.close()
            self.connection = None
