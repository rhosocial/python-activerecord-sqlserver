# tests/rhosocial/activerecord_sqlserver_test/feature/backend/execute/connection/test_reconnect_guards_unit.py
"""Database-free tests for the SQL Server reconnect guards.

The core helper under test is ``ensure_reconnect_allowed``: it refuses to
replace a connection that an active transaction owns
(``ConnectionLostError``).

The fakes below model a session that died: every cursor operation raises a
driver error, and ``close()`` is recorded so a test can prove the old
connection was not torn down. No SQL Server instance is needed.
"""

import asyncio

import pyodbc
import pytest

from rhosocial.activerecord.backend.errors import ConnectionLostError
from rhosocial.activerecord.backend.impl.sqlserver.backend import (
    AsyncSQLServerBackend,
    SQLServerBackend,
)


def _driver_error(message: str = "Communication link failure") -> pyodbc.Error:
    """A lost connection, as pyodbc reports it."""
    return pyodbc.OperationalError("08S01", message)


def _make_backend() -> SQLServerBackend:
    """Build a sync backend without opening a connection."""
    return SQLServerBackend(database="reconnect_guard_db")


def _make_async_backend() -> AsyncSQLServerBackend:
    """Build an async backend without opening a connection."""
    return AsyncSQLServerBackend(database="reconnect_guard_db")


class _DeadCursor:
    """Sync cursor whose every statement fails like a dead session."""

    def __init__(self, error: Exception):
        self.error = error
        self.closed = False

    def execute(self, *args):
        raise self.error

    def fetchone(self):
        raise self.error

    def close(self):
        self.closed = True


class _DeadConnection:
    """Sync connection that is no longer usable."""

    def __init__(self, error: Exception = None, close_error: Exception = None):
        self.error = error or _driver_error()
        self.close_error = close_error
        self.closed = False

    def cursor(self):
        return _DeadCursor(self.error)

    def close(self):
        self.closed = True
        if self.close_error is not None:
            raise self.close_error


class _AsyncDeadCursor(_DeadCursor):
    async def execute(self, *args):
        raise self.error

    async def fetchone(self):
        raise self.error

    async def close(self):
        self.closed = True


class _AsyncDeadConnection(_DeadConnection):
    async def cursor(self):
        return _AsyncDeadCursor(self.error)

    async def close(self):
        self.closed = True
        if self.close_error is not None:
            raise self.close_error


class _LiveCursor:
    def __init__(self):
        self.closed = False

    def execute(self, *args):
        pass

    def fetchone(self):
        return (1,)

    def close(self):
        self.closed = True


class _AsyncLiveCursor(_LiveCursor):
    async def execute(self, *args):
        pass

    async def fetchone(self):
        return (1,)

    async def close(self):
        self.closed = True


class _LiveConnection:
    def __init__(self):
        self.closed = False

    def cursor(self):
        return _LiveCursor()

    def close(self):
        self.closed = True


class _AsyncLiveConnection(_LiveConnection):
    async def cursor(self):
        return _AsyncLiveCursor()

    async def close(self):
        self.closed = True


class _Manager:
    """Transaction manager double with an explicit active flag."""

    def __init__(self, is_active: bool = False, rollback_error: Exception = None):
        self.is_active = is_active
        self.rollback_error = rollback_error
        self.rollback_calls = 0

    def rollback(self):
        self.rollback_calls += 1
        if self.rollback_error is not None:
            raise self.rollback_error


class _AsyncManager(_Manager):
    async def rollback(self):
        self.rollback_calls += 1
        if self.rollback_error is not None:
            raise self.rollback_error


class TestCursorReconnectGuard:
    """The pre-ping must never replace a transaction's connection."""

    def test_get_cursor_refuses_reconnect_inside_transaction(self):
        backend = _make_backend()
        connection = _DeadConnection()
        backend._connection = connection
        backend._transaction_manager = _Manager(is_active=True)

        with pytest.raises(ConnectionLostError):
            backend._get_cursor()

        # The dead connection is still installed: replacing it would split
        # the caller's transaction across two sessions.
        assert backend._connection is connection
        assert connection.closed is False

    def test_ping_refuses_reconnect_inside_transaction(self):
        backend = _make_backend()
        connection = _DeadConnection()
        backend._connection = connection
        backend._transaction_manager = _Manager(is_active=True)

        with pytest.raises(ConnectionLostError):
            backend.ping(reconnect=True)

        assert backend._connection is connection
        assert connection.closed is False

    def test_get_cursor_reconnects_when_idle(self):
        backend = _make_backend()
        backend._connection = _DeadConnection()
        live = _LiveConnection()

        def fake_reconnect():
            backend._connection = live
            return True

        backend._reconnect = fake_reconnect

        cursor = backend._get_cursor()

        assert isinstance(cursor, _LiveCursor)
        assert backend._connection is live

    def test_ping_reconnects_when_idle(self):
        backend = _make_backend()
        backend._connection = _DeadConnection()
        live = _LiveConnection()

        def fake_reconnect():
            backend._connection = live
            return True

        backend._reconnect = fake_reconnect

        assert backend.ping(reconnect=True) is True
        assert backend._connection is live


class TestAsyncCursorReconnectGuard:
    """Async counterpart of the pre-ping guard."""

    @pytest.mark.asyncio
    async def test_get_cursor_refuses_reconnect_inside_transaction(self):
        backend = _make_async_backend()
        connection = _AsyncDeadConnection()
        backend._connection = connection
        backend._transaction_manager = _AsyncManager(is_active=True)

        with pytest.raises(ConnectionLostError):
            await backend._get_cursor()

        assert backend._connection is connection
        assert connection.closed is False

    @pytest.mark.asyncio
    async def test_ping_refuses_reconnect_inside_transaction(self):
        backend = _make_async_backend()
        connection = _AsyncDeadConnection()
        backend._connection = connection
        backend._transaction_manager = _AsyncManager(is_active=True)

        with pytest.raises(ConnectionLostError):
            await backend.ping(reconnect=True)

        assert backend._connection is connection
        assert connection.closed is False

    @pytest.mark.asyncio
    async def test_get_cursor_reconnects_when_idle(self):
        backend = _make_async_backend()
        connection = _AsyncDeadConnection()
        # aioodbc sets ``closed`` after it discards a dead pyodbc connection;
        # only then may the backend replace it.
        connection.closed = True
        backend._connection = connection
        live = _AsyncLiveConnection()

        async def fake_reconnect():
            backend._connection = live
            return True

        backend._reconnect = fake_reconnect

        cursor = await backend._get_cursor()

        assert isinstance(cursor, _AsyncLiveCursor)
        assert backend._connection is live

    @pytest.mark.asyncio
    async def test_get_cursor_keeps_a_connection_still_in_use(self):
        backend = _make_async_backend()
        connection = _AsyncDeadConnection()  # wrapper still open
        backend._connection = connection

        def forbidden_reconnect():
            raise AssertionError("must not replace a connection still in use")

        backend._reconnect = forbidden_reconnect

        with pytest.raises(pyodbc.Error):
            await backend._get_cursor()

        assert backend._connection is connection

    @pytest.mark.asyncio
    async def test_ping_reconnects_when_idle(self):
        backend = _make_async_backend()
        connection = _AsyncDeadConnection()
        connection.closed = True
        backend._connection = connection
        live = _AsyncLiveConnection()

        async def fake_reconnect_locked():
            backend._connection = live
            return True

        # ping holds the connection lock, so it reconnects through the
        # lock-free helper; patching that keeps the test off the wire.
        backend._reconnect_locked = fake_reconnect_locked

        assert await backend.ping(reconnect=True) is True
        assert backend._connection is live

    @pytest.mark.asyncio
    async def test_ping_keeps_a_connection_still_in_use(self):
        backend = _make_async_backend()
        connection = _AsyncDeadConnection()  # wrapper still open
        backend._connection = connection

        assert await backend.ping(reconnect=True) is False
        assert backend._connection is connection


class TestDisconnectClearsState:
    """A failed rollback must not leave the dead connection installed."""

    def test_disconnect_clears_connection_after_rollback_failure(self):
        backend = _make_backend()
        connection = _DeadConnection()
        manager = _Manager(is_active=True, rollback_error=RuntimeError("session is gone"))
        backend._connection = connection
        backend._transaction_manager = manager

        backend.disconnect()

        assert manager.rollback_calls == 1
        assert connection.closed is True
        assert backend._connection is None
        assert backend._cursor is None
        assert backend._transaction_manager is None

    def test_disconnect_clears_connection_after_close_failure(self):
        backend = _make_backend()
        connection = _DeadConnection(close_error=_driver_error())
        backend._connection = connection
        backend._transaction_manager = _Manager()

        backend.disconnect()

        assert backend._connection is None
        assert backend._transaction_manager is None

    def test_disconnect_on_closed_backend_clears_manager(self):
        backend = _make_backend()
        backend._transaction_manager = _Manager()

        backend.disconnect()

        assert backend._transaction_manager is None


class _RollbackReenterManager:
    """Mimics the core manager: the level drops before ROLLBACK executes."""

    def __init__(self, backend):
        self._backend = backend
        self.is_active = True

    async def rollback(self):
        self.is_active = False
        await self._backend._get_cursor()


class TestAsyncDisconnectClearsState:
    """Async counterpart of the disconnect contract."""

    @pytest.mark.asyncio
    async def test_disconnect_clears_connection_after_rollback_failure(self):
        backend = _make_async_backend()
        connection = _AsyncDeadConnection()
        manager = _AsyncManager(is_active=True, rollback_error=RuntimeError("session is gone"))
        backend._connection = connection
        backend._transaction_manager = manager

        await backend.disconnect()

        assert manager.rollback_calls == 1
        assert connection.closed is True
        assert backend._connection is None
        assert backend._cursor is None
        assert backend._transaction_manager is None

    @pytest.mark.asyncio
    async def test_disconnect_clears_connection_after_close_failure(self):
        backend = _make_async_backend()
        connection = _AsyncDeadConnection(close_error=_driver_error())
        backend._connection = connection
        backend._transaction_manager = _AsyncManager()

        await backend.disconnect()

        assert backend._connection is None
        assert backend._transaction_manager is None


    @pytest.mark.asyncio
    async def test_disconnect_does_not_deadlock_when_rollback_reenters_get_cursor(self):
        backend = _make_async_backend()
        backend._connection = _AsyncDeadConnection()
        backend._transaction_manager = _RollbackReenterManager(backend)

        # disconnect() holds the connection lock; the rollback statement must
        # not try to reconnect through it (that would wait on the same lock).
        await asyncio.wait_for(backend.disconnect(), timeout=5)

        assert backend._connection is None
        assert backend._transaction_manager is None


class TestConnectionLock:
    """The lock serialises connection replacement: re-entrant sync, per-loop async."""

    def test_sync_lock_is_reentrant(self):
        backend = _make_backend()

        with backend._connection_lock:
            with backend._connection_lock:
                pass

    def test_connect_keeps_an_existing_connection(self):
        backend = _make_backend()
        connection = _LiveConnection()
        backend._connection = connection

        backend.connect()

        assert backend._connection is connection
        assert connection.closed is False

    def test_async_lock_requires_a_running_loop(self):
        backend = _make_async_backend()

        # Python 3.9 would bind a lock created here to a loop it created
        # implicitly; the backend refuses instead.
        with pytest.raises(RuntimeError):
            backend._lock()

    def test_async_lock_is_per_event_loop(self):
        backend = _make_async_backend()
        seen = []

        async def grab():
            seen.append((asyncio.get_running_loop(), backend._lock()))

        asyncio.run(grab())
        asyncio.run(grab())

        assert isinstance(seen[0][1], asyncio.Lock)
        assert seen[0][1] is not seen[1][1], "a lock must not be shared across loops"

        async def same_loop():
            return backend._lock() is backend._lock()

        assert asyncio.run(same_loop()) is True

    @pytest.mark.asyncio
    async def test_async_connect_keeps_an_existing_connection(self):
        backend = _make_async_backend()
        connection = _AsyncLiveConnection()
        backend._connection = connection

        await backend.connect()

        assert backend._connection is connection
        assert connection.closed is False
