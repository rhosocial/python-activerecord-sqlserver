# src/rhosocial/activerecord/backend/impl/sqlserver/backend/async_backend.py
"""
SQL Server asynchronous backend implementation.

This module provides async connectivity to SQL Server databases
using aioodbc as the async driver wrapper.
"""

import asyncio
import logging
import time
import weakref
from contextlib import asynccontextmanager
from typing import (
    Any,
    AsyncIterator,
    List,
    Optional,
    Protocol,
    Set,
    Tuple,
    runtime_checkable,
)

import pyodbc
from pyodbc import Error as PyODBCError, OperationalError as PyODBCOperationalError

from rhosocial.activerecord.backend.base import AsyncStorageBackend, ensure_reconnect_allowed
from rhosocial.activerecord.backend.base.execution_logging import (
    log_batch_start,
    log_batch_summary,
    log_execution_error,
    log_execution_start,
    log_execution_summary,
)
from rhosocial.activerecord.backend.errors import (
    ConnectionError,
    DatabaseError,
    TransactionError,
)
from rhosocial.activerecord.backend.options import ExecutionOptions, StatementType
from rhosocial.activerecord.backend.result import QueryResult
from rhosocial.activerecord.logging.redaction import unwrap_sensitive
from rhosocial.activerecord.backend.introspection.backend_mixin import IntrospectorBackendMixin
from ..config import SQLServerConnectionConfig
from ..dialect import SQLServerDialect
from ..error_mapping import classify_sqlserver_error
from ..options import noscan_of
from ..async_transaction import AsyncSQLServerTransactionManager
from .backend import SQLServerUnicodeDialect
from ..mixins import SQLServerBackendMixin
from ..query_nodes import (
    health_check_sql,
    identity_columns_sql,
    server_property_value_sql,
    session_identity_sql,
)

try:
    import aioodbc
except ImportError:
    aioodbc = None


@runtime_checkable
class _ClosableConnection(Protocol):
    """A driver wrapper that reports whether its underlying handle is closed."""

    closed: bool


def _connection_closed(connection: Any) -> bool:
    """Whether the driver wrapper reports its underlying handle closed.

    ``aioodbc.Connection`` sets ``closed`` after it discards a dead pyodbc
    connection; anything without that declared state (including ``None``
    before the first connect) is not closed.
    """
    if not isinstance(connection, _ClosableConnection):
        return False
    return bool(connection.closed)


def _read_cursor_noscan(cursor: "pyodbc.Cursor") -> Optional[bool]:
    """Read the driver's native ``noscan`` flag on the cursor's own thread."""
    return cursor.noscan


def _write_cursor_noscan(cursor: "pyodbc.Cursor", value: Optional[bool]) -> None:
    """Set the driver's native ``noscan`` flag on the cursor's own thread."""
    cursor.noscan = value


class AsyncSQLServerBackend(
    IntrospectorBackendMixin,
    SQLServerBackendMixin,
    AsyncStorageBackend
):
    """Asynchronous SQL Server backend using aioodbc.
    
    This backend provides async connectivity to Microsoft SQL Server
    databases using the aioodbc driver. It supports:
    
    - Async connection management with automatic reconnection
    - Async transaction management with savepoint support
    - OUTPUT clause for returning modified data
    - SQL Server-specific data types
    - Async error handling and conversion
    
    Example:
        >>> backend = AsyncSQLServerBackend(
        ...     host="localhost",
        ...     database="mydb",
        ...     trusted_connection=True
        ... )
        >>> await backend.connect()
        >>> result = await backend.execute("SELECT * FROM users WHERE id = ?", (1,))
        >>> print(result.data)
        >>> await backend.disconnect()
    """

    # ``AsyncSQLServerBackend`` would otherwise be named
    # ``rhosocial.activerecord.backend.asyncsqlserver``; share the sync name so
    # both halves of the backend emit to one library logger.
    _logger_name = "rhosocial.activerecord.backend.sqlserver"

    CONNECTION_ERROR_CODES = {
        53, 64, 232, 233, 18456, 4060, 40197, 40501, 40613, 11001,
    }
    
    def __init__(self, **kwargs):
        """Initialize async SQL Server backend.
        
        Args:
            connection_config: SQLServerConnectionConfig instance, or
            host: Database server host (default: localhost)
            port: Database server port (default: 1433)
            database: Database name (required)
            username: Username for SQL authentication
            password: Password for SQL authentication
            trusted_connection: Use Windows Authentication (default: False)
            driver: ODBC driver name (default: ODBC Driver 17 for SQL Server)
            version: Expected SQL Server version tuple (default: (16, 0, 0))
            deployment_target: Deployment target label for capability gates
        """
        if aioodbc is None:
            raise ImportError(
                "aioodbc is required for async SQL Server support. "
                "Install it with: pip install aioodbc"
            )
        
        version = kwargs.pop('version', None) or (16, 0, 0)
        deployment_target = kwargs.pop('deployment_target', None)
        
        connection_config = kwargs.get('connection_config')
        
        if connection_config is None:
            config_params = {}
            sqlserver_params = [
                'host', 'port', 'database', 'deployment_target', 'username', 'password',
                'trusted_connection', 'driver', 'encrypt',
                'trust_server_certificate',
                'client_certificate', 'client_key', 'client_key_password',
                'host_name_in_certificate',
                'timeout', 'query_timeout',
                'autocommit', 'charset', 'pool_size', 'pool_timeout',
            ]
            
            for param in sqlserver_params:
                if param in kwargs:
                    config_params[param] = kwargs[param]
            if deployment_target is not None:
                config_params["deployment_target"] = deployment_target
            
            if 'host' not in config_params:
                config_params['host'] = 'localhost'
            if 'port' not in config_params:
                config_params['port'] = 1433
            
            kwargs['connection_config'] = SQLServerConnectionConfig(**config_params)
        
        super().__init__(**kwargs)
        
        configured_target = (
            self.config.deployment_target
            if isinstance(self.config, SQLServerConnectionConfig)
            else None
        )
        if deployment_target is not None:
            configured_target = deployment_target
        self.deployment_target = (
            configured_target if configured_target is not None else "sqlserver"
        )
        self._version = version
        self._dialect = SQLServerUnicodeDialect(
            version,
            deployment_target=self.deployment_target,
        )
        self._connection = None
        self._transaction_manager = None
        # Serialises connect/disconnect/reconnect/ping across tasks, one lock
        # per running event loop: an asyncio.Lock binds its waiters to the
        # loop that uses it (and binds at construction on Python 3.9), so a
        # backend shared by several loops must not share one lock. Locks are
        # only ever created inside a running loop.
        self._connection_locks = weakref.WeakKeyDictionary()
        # True while connect() initialises the session: the freshly opened
        # connection needs no liveness probe, and probing there would try to
        # reconnect under the lock its own caller already holds.
        self._connecting = False
        # True while disconnect() tears the session down: a rollback runs a
        # statement through _get_cursor, and a probe failure there would try
        # to reconnect under the lock disconnect already holds.
        self._disconnecting = False
        self._default_suggestions_cache = None

        self._register_sqlserver_adapters()

        self.log(logging.INFO, f"AsyncSQLServerBackend initialized (version {version})")
    
    @property
    def dialect(self) -> SQLServerDialect:
        """Get the SQL Server dialect instance."""
        return self._dialect
    
    def _register_sqlserver_adapters(self) -> None:
        """Register SQL Server-specific type adapters (async mirror)."""
        from ..adapters import (
            SQLServerUUIDAdapter,
            SQLServerDateTimeAdapter,
            SQLServerDateTimeOffsetAdapter,
            SQLServerDateAdapter,
            SQLServerTimeAdapter,
            SQLServerJSONAdapter,
            SQLServerXMLAdapter,
            SQLServerDecimalAdapter,
            SQLServerGeometryAdapter,
            SQLServerVectorAdapter,
            SQLServerBitStringAdapter,
            SQLServerRangeAdapter,
            SQLServerMacAddressAdapter,
            SQLServerIPAddressAdapter,
            SQLServerHierarchyIdAdapter,
        )
        sqlserver_adapters = [
            SQLServerUUIDAdapter(),
            SQLServerDateTimeAdapter(),
            SQLServerDateTimeOffsetAdapter(),
            SQLServerDateAdapter(),
            SQLServerTimeAdapter(),
            SQLServerJSONAdapter(),
            SQLServerXMLAdapter(),
            SQLServerDecimalAdapter(),
            SQLServerGeometryAdapter(),
            SQLServerVectorAdapter(),
            SQLServerBitStringAdapter(),
            SQLServerRangeAdapter(),
            SQLServerMacAddressAdapter(),
            SQLServerIPAddressAdapter(),
            # Registered under the ``hierarchyid`` column type only (see the
            # sync backend's note): never under a Python target.
            SQLServerHierarchyIdAdapter(),
        ]
        for adapter in sqlserver_adapters:
            for py_type, db_types in adapter.supported_types.items():
                for db_type in db_types:
                    self.adapter_registry.register(adapter, py_type, db_type, allow_override=True)

        import datetime as dt
        import decimal
        import uuid

        type_map = [
            (SQLServerDateTimeAdapter(),      dt.datetime, dt.datetime),
            (SQLServerDateTimeOffsetAdapter(), dt.datetime, "datetimeoffset"),
            (SQLServerDateAdapter(),           dt.date,     dt.date),
            (SQLServerTimeAdapter(),           dt.time,     dt.time),
            (SQLServerDecimalAdapter(),        decimal.Decimal, decimal.Decimal),
            (SQLServerUUIDAdapter(),           uuid.UUID,   str),
        ]
        for adapter, py_type, db_type in type_map:
            self.adapter_registry.register(adapter, py_type, db_type, allow_override=True)

        self.log(logging.DEBUG, "Registered SQL Server-specific type adapters (async).")
    
    @property
    def transaction_manager(self) -> "AsyncSQLServerTransactionManager":
        """Get the async transaction manager."""
        if not self._transaction_manager:
            self._transaction_manager = AsyncSQLServerTransactionManager(self, self.logger)
        return self._transaction_manager
    
    def _lock(self) -> asyncio.Lock:
        """The connection lock for the running loop, created inside it.

        One lock per loop keeps a shared backend from binding a waiter (or,
        on Python 3.9, the lock itself) to another loop. ``get_running_loop``
        also makes it impossible to construct a lock outside a running loop.
        """
        loop = asyncio.get_running_loop()
        lock = self._connection_locks.get(loop)
        if lock is None:
            lock = asyncio.Lock()
            self._connection_locks[loop] = lock
        return lock

    def _connection_replaceable(self) -> bool:
        """Whether a failed connection can be replaced without racing others.

        aioodbc discards its underlying pyodbc connection after a real
        connection-close error, so a closed wrapper means nothing else can be
        using the old handle and closing it again is a no-op. A wrapper that
        is still open after a failed probe is either busy with another
        command (one connection shared by concurrent tasks) or the error is
        the caller's to see; closing it there would pull the handle out from
        under the driver's own worker threads.
        """
        return _connection_closed(self._connection)

    async def connect(self) -> None:
        """Establish async connection to SQL Server database.
        
        Raises:
            ConnectionError: If connection fails
        """
        async with self._lock():
            await self._connect_locked()

    async def _connect_locked(self) -> None:
        """Open the connection; the caller holds ``_connection_lock``."""
        if self._connection is not None:
            # Two tasks that both saw "no connection" must not each open one.
            return
        try:
            conn_str = self.config.create_connection_string()

            self.log(
                logging.INFO,
                f"Connecting to SQL Server (async): {self.config.host}:{self.config.port}/{self.config.database}"
            )

            self._connecting = True
            try:
                self._connection = await aioodbc.connect(
                    dsn=conn_str,
                    autocommit=self.config.autocommit,
                    timeout=self.config.timeout
                )

                self.log(logging.INFO, "Async connection to SQL Server established")
                await self.introspect_and_adapt()
            finally:
                self._connecting = False

        except Exception as e:
            self.log(logging.DEBUG, f"Failed to connect to SQL Server: {str(e)}")
            raise ConnectionError(f"Failed to connect to SQL Server: {str(e)}") from e
    
    async def disconnect(self) -> None:
        """Close async connection to SQL Server database."""
        async with self._lock():
            await self._disconnect_locked()

    async def _disconnect_locked(self) -> None:
        """Close the connection; the caller holds ``_connection_lock``.

        An active transaction is rolled back first. The connection object and
        the transaction manager are cleared in ``finally`` even when that
        rollback fails (the usual case when the session already died): keeping
        a dead connection installed would let the next statement run outside
        the caller's transaction.
        """
        connection = self._connection
        manager = self._transaction_manager
        if connection is None:
            self._connection = None
            self._cursor = None
            self._transaction_manager = None
            self.log(logging.DEBUG, "Disconnect called on already closed connection")
            return

        self.log(logging.INFO, "Disconnecting from SQL Server database")
        previous = self._disconnecting
        self._disconnecting = True
        try:
            if manager is not None and manager.is_active:
                self.log(logging.WARNING, "Active transaction detected during disconnect, rolling back")
                try:
                    await manager.rollback()
                except Exception as exc:  # noqa: BLE001 - the close must still run
                    self.log(
                        logging.WARNING,
                        f"Rollback during disconnect failed; the transaction outcome is "
                        f"unknown and the manager is discarded: {exc}",
                    )
            await connection.close()
            self.log(logging.INFO, "Async connection to SQL Server closed")
        except Exception as e:
            self.log(logging.WARNING, f"Error during disconnect: {str(e)}")
        finally:
            self._disconnecting = previous
            self._connection = None
            self._cursor = None
            self._transaction_manager = None

    async def _probe_connection(self) -> None:
        """Run the liveness probe; raise when the session no longer answers.

        aioodbc discards its underlying pyodbc connection after a
        connection-close error, so a wrapper that already reports ``closed``
        is treated as a failed probe instead of failing later with an
        ``AttributeError`` from ``cursor()``.
        """
        if _connection_closed(self._connection):
            raise PyODBCOperationalError("08S01", "connection is closed")
        probe, probe_params = health_check_sql(self.dialect)
        probe_cursor = await self._connection.cursor()
        try:
            await probe_cursor.execute(probe, probe_params)
            await probe_cursor.fetchone()
        finally:
            await probe_cursor.close()

    async def _get_cursor(self):
        """Get an async database cursor, ensuring the connection is alive.

        Mirrors the synchronous pre-ping: a dead idle session is replaced
        transparently, but never while a transaction owns it (the guard raises
        ``ConnectionLostError`` instead).
        """
        if not self._connection:
            self.log(logging.DEBUG, "No connection, connecting...")
            await self.connect()
            return await self._connection.cursor()

        if not self._connecting and not self._disconnecting:
            try:
                await self._probe_connection()
            except (PyODBCError, OSError) as error:
                self.log(logging.DEBUG, f"Connection lost, reconnecting: {str(error)}")
                ensure_reconnect_allowed(self, "reconnect after a lost connection")
                if not self._connection_replaceable():
                    # Another task is still using this connection (or the
                    # error is not a loss): replacing it would race the driver.
                    raise
                if not await self._reconnect():
                    raise ConnectionError(
                        "Failed to reconnect to SQL Server after the connection was lost"
                    ) from error

        return await self._connection.cursor()

    async def _reconnect(self) -> bool:
        """Attempt to reconnect to the SQL Server instance.

        Returns:
            True if reconnection was successful, False otherwise.

        Raises:
            ConnectionLostError: If a transaction owns the connection.
        """
        stale = self._connection
        async with self._lock():
            # Another task may have replaced the connection while this one
            # waited for the lock; reconnecting again would kill a healthy one.
            if self._connection is not None and self._connection is not stale:
                return True
            return await self._reconnect_locked()

    async def _reconnect_locked(self) -> bool:
        """Replace the connection; the caller holds ``_connection_lock``."""
        ensure_reconnect_allowed(self, "reconnect")
        if not self._connection_replaceable():
            self.log(
                logging.DEBUG,
                "Not reconnecting: the connection is still in use",
            )
            return False
        try:
            self.log(logging.INFO, "Attempting to reconnect...")
            await self._disconnect_locked()
            await self._connect_locked()
            self.log(logging.INFO, "Reconnection successful")
            return True
        except Exception as exc:
            self.log(logging.WARNING, f"Reconnection failed: {str(exc)}")
            return False

    async def _execute_control_sql_async(self, sql: str) -> None:
        """Run a session-control statement through the mapped error path."""
        cursor = await self._get_cursor()
        try:
            await cursor.execute(sql)
        except Exception as exc:
            await self._handle_error(exc)
        finally:
            await self._close_cursor_quietly_async(cursor)

    async def _close_cursor_quietly_async(self, cursor) -> None:
        """Close an async cursor, logging rather than masking an in-flight error."""
        try:
            await cursor.close()
        except Exception as exc:
            self.log(logging.DEBUG, f"Failed to close cursor: {exc}")

    async def _execute_control_sql_async_quietly(self, sql: str) -> None:
        """Run a cleanup statement without masking the original failure."""
        try:
            await self._execute_control_sql_async(sql)
        except Exception as exc:
            self.log(logging.WARNING, f"Failed to reset session state ({sql}): {exc}")

    async def _reset_identity_insert_quietly(self, table: str) -> None:
        """Turn ``IDENTITY_INSERT`` off without replacing an in-flight failure."""
        try:
            await self.set_identity_insert(table, False)
        except Exception as exc:
            self.log(
                logging.WARNING,
                f"Failed to disable IDENTITY_INSERT for {table}: {exc}",
            )

    async def _get_scope_identity_async(self) -> Optional[int]:
        """Get the identity value of the last INSERT via @@IDENTITY."""
        sql, params = session_identity_sql(self.dialect)
        cursor = await self._get_cursor()
        try:
            await cursor.execute(sql, params)
            row = await cursor.fetchone()
        except Exception as exc:
            await self._handle_error(exc)
        finally:
            await self._close_cursor_quietly_async(cursor)
        if row and row[0] is not None:
            return int(row[0])
        return None

    async def set_identity_insert(self, table: str, on: bool = True) -> None:
        """Enable or disable IDENTITY_INSERT for a table (async)."""
        sql, _params = self.dialect.format_set_identity_insert(table, on)
        await self._execute_control_sql_async(sql)

    async def _get_identity_columns_async(self, table_name: str) -> Set[str]:
        """Return the set of identity column names for a table (async, cached)."""
        cache_key = table_name.lower()
        if cache_key in self._identity_columns_cache:
            return self._identity_columns_cache[cache_key]
        columns: Set[str] = set()
        try:
            sql, params = identity_columns_sql(self.dialect, table_name)
            async with await self._get_cursor() as cursor:
                await cursor.execute(sql, params)
                for row in await cursor.fetchall():
                    columns.add(str(row[0]).lower())
        except Exception:
            columns = set()
        self._identity_columns_cache[cache_key] = columns
        return columns
    
    async def execute(
        self,
        sql: str,
        params: Optional[Tuple] = None,
        *,
        options=None,
        **kwargs
    ) -> QueryResult:
        """Execute a SQL statement asynchronously.
        
        Args:
            sql: SQL statement to execute
            params: Optional parameters for the SQL statement
            options: Execution options (ExecutionOptions)
            **kwargs: Additional keyword arguments
        
        Returns:
            QueryResult containing the query results
        """
        from rhosocial.activerecord.backend.options import ExecutionOptions, StatementType

        sql_upper = sql.strip().upper()

        if options is None:
            if sql_upper.startswith(("SELECT", "WITH", "EXEC", "EXECUTE")):
                stmt_type = StatementType.DQL
            elif sql_upper.startswith(("INSERT", "UPDATE", "DELETE", "MERGE")):
                stmt_type = StatementType.DML
            else:
                stmt_type = StatementType.DDL

            column_mapping = kwargs.get("column_mapping")
            column_adapters = kwargs.get("column_adapters")

            options = ExecutionOptions(
                stmt_type=stmt_type,
                column_adapters=column_adapters,
                column_mapping=column_mapping,
            )
        else:
            if "column_mapping" in kwargs:
                options.column_mapping = kwargs["column_mapping"]
            if "column_adapters" in kwargs:
                options.column_adapters = kwargs["column_adapters"]
        
        explain_split = self._split_explain_statement(sql)
        if explain_split is not None:
            set_clause, statement = explain_split
            if params:
                from rhosocial.activerecord.backend.impl.sqlserver.mixins.backend_mixin import (
                    _inline_plan_params,
                )

                statement = _inline_plan_params(statement, params)
                params = None
            if set_clause.upper().startswith("STATISTICS"):
                return await self._execute_explain_actual(
                    statement,
                    params,
                    xml=set_clause.upper().endswith("XML"),
                )
            await self._execute_control_sql_async(f"SET {set_clause} ON")
            try:
                return await self._execute_statement(statement, params, options)
            finally:
                await self._execute_control_sql_async_quietly(f"SET {set_clause} OFF")
        
        return await self._execute_statement(sql, params, options)
    
    @asynccontextmanager
    async def _cursor_noscan(self, cursor: Any, noscan: Optional[bool]) -> AsyncIterator[None]:
        if noscan is None:
            yield
            return

        impl = cursor._impl
        run_operation = cursor._run_operation
        previous = await run_operation(_read_cursor_noscan, impl)
        try:
            await run_operation(_write_cursor_noscan, impl, noscan)
            yield
        finally:
            await run_operation(_write_cursor_noscan, impl, previous)

    async def _execute_statement(
        self, sql: str, params: Optional[Tuple], options, start_time: Optional[float] = None
    ) -> QueryResult:
        """Execute one statement without re-entering the backend overrides."""
        sql_upper = sql.strip().upper()
        params = unwrap_sensitive(params)
        log_execution_start(self, sql, params, options)

        if not self._connection:
            await self.connect()
        
        if start_time is None:
            start_time = time.perf_counter()
        
        try:
            # Prepare parameters using adapter suggestions
            all_suggestions = self.suggest_data_adapters().table
            prepared_params = params
            if params:
                param_adapters = []
                for param_value in params:
                    py_type = type(param_value)
                    entry = all_suggestions.get(py_type)
                    param_adapters.append(None if entry is None else entry.value)
                prepared_params = self.prepare_parameters(params, param_adapters)
            
            async with await self._get_cursor() as cursor:
                final_sql, final_params = self._prepare_sql_and_params(sql, prepared_params)
                identity_columns = None
                table_name = self._insert_table_name(final_sql)
                if table_name is not None:
                    identity_columns = await self._get_identity_columns_async(table_name)
                identity_table = self._identity_insert_info(
                    final_sql, final_params, identity_columns
                )
                if identity_table is not None:
                    await self.set_identity_insert(identity_table, True)
                try:
                    async with self._cursor_noscan(cursor, noscan_of(options)):
                        await cursor.execute(final_sql, final_params or ())
                finally:
                    if identity_table is not None:
                        await self._reset_identity_insert_quietly(identity_table)
                
                is_select = (
                    options.process_result_set
                    if options.process_result_set is not None
                    else options.stmt_type == StatementType.DQL
                )
                data = None
                if is_select and cursor.description:
                    rows = await cursor.fetchall()
                    column_names = [desc[0].strip('"') for desc in cursor.description]
                    adapters = options.column_adapters or {}
                    mapping = options.column_mapping or {}
                    data = []
                    for row in rows:
                        row_dict = dict(zip(column_names, row))
                        adapted_row = self.adapt_row_types(row_dict, adapters)
                        final_row = self.remap_row_columns(adapted_row, mapping)
                        data.append(final_row)
                elif options.process_result_set is not False and cursor.description:
                    # Auto-detect a produced result set (e.g. an OUTPUT clause) so
                    # DML returning rows is not dropped, while an explicit False
                    # still suppresses processing just like the synchronous path.
                    try:
                        rows = await cursor.fetchall()
                        column_names = [desc[0].strip('"') for desc in cursor.description]
                        adapters = options.column_adapters or {}
                        mapping = options.column_mapping or {}
                        data = []
                        for row in rows:
                            row_dict = dict(zip(column_names, row))
                            adapted_row = self.adapt_row_types(row_dict, adapters)
                            final_row = self.remap_row_columns(adapted_row, mapping)
                            data.append(final_row)
                    except Exception:
                        data = None
                
                duration = time.perf_counter() - start_time
                
                await self._handle_auto_commit_if_needed()

                log_execution_summary(
                    self, options.stmt_type, sql, cursor, data, duration, options
                )
                
                result = self._create_query_result(cursor, data, duration)

                if options.stmt_type == StatementType.DML and sql_upper.startswith("INSERT"):
                    scope_id = await self._get_scope_identity_async()
                    if scope_id is not None:
                        result.last_insert_id = scope_id

                return result
                
        except Exception as e:
            log_execution_error(self, e, options)
            if isinstance(e, DatabaseError):
                raise
            await self._handle_error(e)
            raise DatabaseError(str(e)) from e
    
    async def _execute_explain_actual(
        self,
        statement_sql: str,
        params: Optional[Tuple] = None,
        *,
        xml: bool = False,
    ) -> QueryResult:
        """Execute a statement with STATISTICS on and return only the plan.

        The statement's own result set comes first and the plan afterwards;
        every set is consumed and the one that looks like a plan is returned.
        """
        from rhosocial.activerecord.backend.impl.sqlserver.mixins.backend_mixin import (
            _plan_result_set,
        )

        switch = "STATISTICS XML" if xml else "STATISTICS PROFILE"
        await self._execute_control_sql_async(f"SET {switch} ON")
        cursor = await self._get_cursor()
        start = time.perf_counter()
        try:
            params = unwrap_sensitive(params)
            if params:
                await cursor.execute(statement_sql, params)
            else:
                await cursor.execute(statement_sql)
            collected = []
            while True:
                if cursor.description is not None:
                    columns = [column[0] for column in cursor.description]
                    collected.append((columns, await cursor.fetchall()))
                if not await cursor.nextset():
                    break
            duration = time.perf_counter() - start
            plan = None
            for columns, rows in collected:
                if _plan_result_set(columns):
                    plan = (columns, rows)
            if plan is None and collected:
                plan = collected[-1]
            columns, rows = plan if plan is not None else ([], [])
            data = [dict(zip(columns, row)) for row in rows]
            return self._create_query_result(cursor, data, duration)
        finally:
            await self._close_cursor_quietly_async(cursor)
            await self._execute_control_sql_async_quietly(f"SET {switch} OFF")

    async def execute_many(
        self,
        sql: str,
        params_list: List[Tuple],
        *,
        options: Optional[ExecutionOptions] = None,
    ) -> Optional[QueryResult]:
        """Execute the same SQL statement multiple times asynchronously.

        Args:
            sql: SQL statement to execute
            params_list: List of parameter tuples
            options: ExecutionOptions carrying the logging context

        Returns:
            QueryResult with affected_rows populated
        """
        if options is None:
            options = ExecutionOptions(stmt_type=StatementType.DML)
        params_list = [unwrap_sensitive(params) for params in params_list]
        log_batch_start(self, sql, params_list, options)

        if not self._connection:
            await self.connect()

        start_time = time.perf_counter()

        try:
            async with await self._get_cursor() as cursor:
                if not params_list:
                    duration = time.perf_counter() - start_time
                    log_batch_summary(self, sql, params_list, 0, duration, options)
                    return QueryResult(affected_rows=0, data=None, duration=duration)

                await cursor.executemany(sql, params_list)

                duration = time.perf_counter() - start_time
                affected_rows = cursor.rowcount

                log_batch_summary(self, sql, params_list, affected_rows, duration, options)
                await self._handle_auto_commit_if_needed()

                return QueryResult(affected_rows=affected_rows, data=None, duration=duration)

        except Exception as e:
            log_execution_error(self, e, options)
            if isinstance(e, DatabaseError):
                raise
            await self._handle_error(e)
            # Same defensive fallback as the sync batch path.
            raise DatabaseError(str(e)) from e
    
    async def get_server_version(self) -> Tuple[int, int, int]:
        """Get SQL Server server version.
        
        Returns:
            Tuple of (major, minor, patch) version numbers
        """
        if not self._connection:
            await self.connect()
        
        try:
            probe, probe_params = server_property_value_sql(
                self.dialect, "ProductVersion"
            )
            async with await self._get_cursor() as cursor:
                await cursor.execute(probe, probe_params)
                row = await cursor.fetchone()
                
                if row:
                    version_str = row[0]
                    parts = version_str.split('.')
                    major = int(parts[0]) if len(parts) > 0 else 0
                    minor = int(parts[1]) if len(parts) > 1 else 0
                    patch = int(parts[2]) if len(parts) > 2 else 0
                    
                    version = (major, minor, patch)
                    self.log(logging.INFO, f"SQL Server version: {major}.{minor}.{patch}")
                    return version
                
        except Exception as e:
            self.log(logging.WARNING, f"Could not determine SQL Server version: {str(e)}")
        
        return self._version
    
    async def get_edition(self) -> str:
        """Read the server's ``SERVERPROPERTY('Edition')`` label.

        The sync ``get_edition`` in :class:`SQLServerBackendMixin` drives a
        synchronous cursor, which does not exist on this backend, so this
        override is the async half of the same question.
        """
        if not self._connection:
            await self.connect()

        try:
            probe, probe_params = server_property_value_sql(
                self.dialect, "Edition"
            )
            async with await self._get_cursor() as cursor:
                await cursor.execute(probe, probe_params)
                row = await cursor.fetchone()
                if row:
                    return row[0]

        except Exception as e:
            self.log(logging.WARNING, f"Could not determine SQL Server edition: {str(e)}")

        return ""

    async def ping(self, reconnect: bool = True) -> bool:
        """Ping the SQL Server asynchronously.
        
        Args:
            reconnect: If True, attempt to reconnect if connection is dead
        
        Returns:
            True if connection is alive

        Raises:
            ConnectionLostError: If a reconnect is needed while a transaction
                is active. The transaction owns the connection; replacing it
                would split the caller's work across two sessions.
        """
        async with self._lock():
            return await self._ping_locked(reconnect)

    async def _ping_locked(self, reconnect: bool) -> bool:
        """Probe the connection; the caller holds ``_connection_lock``."""
        if not self._connection:
            self.log(logging.DEBUG, "No active connection during ping")
            if not reconnect:
                return False
            ensure_reconnect_allowed(self, "ping")
            try:
                self.log(logging.INFO, "Reconnecting during ping")
                await self._connect_locked()
                return True
            except ConnectionError as e:
                self.log(logging.WARNING, f"Reconnection failed during ping: {str(e)}")
                return False

        try:
            self.log(logging.DEBUG, "Testing the connection with a liveness probe")
            await self._probe_connection()
            return True

        except (PyODBCError, OSError) as e:
            self.log(logging.WARNING, f"Ping failed: {str(e)}")
            if not reconnect:
                return False
            # Raises ConnectionLostError instead of returning False when a
            # transaction owns the connection.
            if await self._reconnect_locked():
                return True
            self.log(logging.WARNING, "Reconnection failed after ping")
            return False
    
    async def introspect_and_adapt(self) -> None:
        """Introspect backend and adapt to actual server capabilities."""
        if not self._connection:
            await self.connect()
        
        actual_version = await self.get_server_version()
        # Same empty-answer handling as the sync adapt path.
        actual_edition = await self.get_edition() or None
        if self._version != actual_version:
            self._version = actual_version
            self._dialect = SQLServerUnicodeDialect(
                actual_version,
                deployment_target=self.deployment_target,
                edition=actual_edition,
            )
            self.log(logging.INFO, f"Adapted to SQL Server version {actual_version}")
        else:
            # The dialect may predate this probe; record the edition on it.
            self._dialect.edition = actual_edition
    
    async def executescript(self, sql_script: str) -> None:
        """Execute a multi-statement SQL script asynchronously.
        
        Args:
            sql_script: SQL script with GO separators
        """
        self.log(logging.DEBUG, "Executing SQL script (async)")
        start_time = time.perf_counter()
        
        if not self._connection:
            await self.connect()
        
        try:
            batches = sql_script.split('GO')
            
            for batch in batches:
                batch = batch.strip()
                if not batch:
                    continue
                async with await self._get_cursor() as cursor:
                    await cursor.execute(batch)
            
            await self._handle_auto_commit_if_needed()
            duration = time.perf_counter() - start_time
            self.log(logging.INFO, f"SQL script executed successfully, duration={duration:.3f}s")
            
        except Exception as e:
            self.log(logging.DEBUG, f"Error executing SQL script: {str(e)}")
            if isinstance(e, DatabaseError):
                raise
            await self._handle_error(e)
            raise DatabaseError(str(e)) from e
    
    async def _handle_error(self, error: Exception) -> None:
        """Handle SQL Server-specific errors asynchronously.

        Uses the same code -> class -> message recognition order as the sync
        backend, so both halves translate a driver failure identically.

        Args:
            error: The exception to handle

        Raises:
            Appropriate backend exception
        """
        # A framework error already carries its phase semantics; re-mapping it
        # would replace the original type with a generic driver error.
        if isinstance(error, DatabaseError):
            raise error
        mapped = classify_sqlserver_error(error)
        self._log_classified_error(error, mapped)
        raise mapped from error
    
    async def _handle_auto_commit_if_needed(self) -> None:
        """Handle auto-commit for async operations."""
        if not self.in_transaction and self._connection:
            if not self.config.autocommit:
                await self._handle_auto_commit()

    async def _handle_auto_commit(self) -> None:
        """Commit outside a transaction, surfacing a failure as a transaction error."""
        if self._connection is None or self.config.autocommit:
            return
        cursor = await self._get_cursor()
        try:
            await cursor.execute("COMMIT")
        except Exception as exc:
            raise TransactionError("Auto-commit failed") from exc
        finally:
            await self._close_cursor_quietly_async(cursor)
        self.log(logging.DEBUG, "Auto-committed operation")
    
    def _create_introspector(self):
        """Create a SQL Server introspector."""
        from ..introspection import AsyncSQLServerIntrospector
        from rhosocial.activerecord.backend.introspection.executor import AsyncIntrospectorExecutor
        return AsyncSQLServerIntrospector(self, AsyncIntrospectorExecutor(self))
