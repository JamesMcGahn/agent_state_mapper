from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:

    from ..cli import CLI
    from ..models.db import DBSettings

from mssql_python import connect, Error as SQLERROR, OperationalError
from ..errors.db import DBConnectionError, DBQueryError
from .db_connect import DBConnect
from mssql_python import Cursor


class SQLConnectionManager(DBConnect[Cursor]):
    def __init__(self, cli: CLI):
        super().__init__(cli)
        self.connection = None

    def connect(self, settings: DBSettings):
        server = settings.server
        user_name = settings.user_name
        password = settings.password
        database = settings.database
        SQL_CONNECTION_STRING = f"Server={server};Database={database};UID={user_name};PWD={password};Encrypt=yes;TrustServerCertificate=yes"

        try:
            if self.connection is not None:
                msg = f"{self.__class__.__name__} is already connected."
                raise RuntimeError(msg)
            self.connection = connect(SQL_CONNECTION_STRING)
        except OperationalError as e:
            if "Client unable to establish connection" in str(e):
                message = f"Could not connect to SQL Server for {server}. If you're off-network, check your VPN connection."
                self._cli.print_error(message)
                raise DBConnectionError(message) from e

            else:
                self._cli.print_error(
                    f"{self.__class__.__name__}: Operational Error - {e}"
                )
                raise
        except Exception as e:
            self._cli.print_error(f"{self.__class__.__name__}: Error - {e}")
            raise

    def execute_query(self, query, params=None) -> Cursor:
        cursor = self.connection.cursor()
        try:
            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)
        except SQLERROR as e:
            self._cli.print_error(f"{self.__class__.__name__}: Error {e}")
            self.clean_up_cursor(cursor)
            raise DBQueryError from e

        except Exception as e:
            self._cli.print_error(f"{self.__class__.__name__}: Error {e}")
            self.clean_up_cursor(cursor)
            raise
        return cursor

    def clean_up_cursor(self, cursor: Cursor) -> None:
        if cursor:
            cursor.close()

    def disconnect(self):
        """
        Close the connection to the SQLite database.
        """
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    def fetch_all(
        self, query, params: tuple[Any, ...] | None = None
    ) -> list[tuple[Any, ...]]:
        """
        Execute a query and return all results.

        :param query: The SQL query to execute.
        :param params: Optional tuple of parameters to use in the query.
        :return: A list of rows from the result set.
        """
        cursor = self.execute_query(query, params)
        try:
            return [tuple(row) for row in cursor.fetchall()]
        except SQLERROR as e:
            self._cli.print_error(f"{self.__class__.__name__}: Error {e}")
            raise DBQueryError from e
        finally:
            self.clean_up_cursor(cursor)

    def fetch_one(
        self, query, params: tuple[Any, ...] | None = None
    ) -> tuple[Any, ...] | None:
        """
        Execute a query and return a single result.

        :param query: The SQL query to execute.
        :param params: Optional tuple of parameters to use in the query.
        :return: A single row from the result set.
        """
        cursor = self.execute_query(query, params)
        try:
            row = cursor.fetchone()
            return tuple(row) if row is not None else None
        except SQLERROR as e:
            self._cli.print_error(f"{self.__class__.__name__}: Error {e}")
            raise DBQueryError from e
        finally:
            self.clean_up_cursor(cursor)
