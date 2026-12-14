# tests/rhosocial/activerecord_sqlserver_test/feature/backend/execute/transaction/test_transaction_isolation_levels.py
"""
SQL Server transaction isolation level tests.

This module tests transaction isolation levels for both sync and async backends.
"""
import pytest
import pytest_asyncio
from decimal import Decimal

from rhosocial.activerecord.backend.errors import (
    DatabaseError,
    UnsupportedIsolationLevelError,
)
from rhosocial.activerecord.backend.options import ExecutionOptions
from rhosocial.activerecord.backend.schema import StatementType
from rhosocial.activerecord.backend.suggestion import IsolationVerdict
from rhosocial.activerecord.backend.transaction import IsolationLevel

DDL_OPTIONS = ExecutionOptions(stmt_type=StatementType.DDL)

CLAIMED_LEVELS = (
    IsolationLevel.READ_UNCOMMITTED,
    IsolationLevel.READ_COMMITTED,
    IsolationLevel.REPEATABLE_READ,
    IsolationLevel.SERIALIZABLE,
    IsolationLevel.SNAPSHOT,
)

SESSION_LEVEL_CODES = {
    IsolationLevel.READ_UNCOMMITTED: 1,
    IsolationLevel.READ_COMMITTED: 2,
    IsolationLevel.REPEATABLE_READ: 3,
    IsolationLevel.SERIALIZABLE: 4,
    IsolationLevel.SNAPSHOT: 5,
}


def _session_isolation_code(backend):
    """Read back the isolation level the session is actually running under."""
    rows = backend.fetch_all(
        "SELECT transaction_isolation_level FROM sys.dm_exec_sessions "
        "WHERE session_id = @@SPID"
    )
    return int(rows[0]["transaction_isolation_level"])


class TestTransactionIsolation:
    """Synchronous transaction isolation level tests."""

    @pytest.fixture
    def test_table(self, sqlserver_backend_single):
        """Create a test table."""
        sqlserver_backend_single.execute("DROP TABLE IF EXISTS test_isolation_table")
        sqlserver_backend_single.execute("""
            CREATE TABLE test_isolation_table (
                id INT IDENTITY(1,1) PRIMARY KEY,
                name NVARCHAR(255),
                amount DECIMAL(10, 2)
            )
        """)
        yield "test_isolation_table"
        sqlserver_backend_single.execute("DROP TABLE IF EXISTS test_isolation_table")

    def test_set_isolation_level_before_transaction(self, sqlserver_backend_single, test_table):
        """Test setting isolation level before starting a transaction."""
        tx_manager = sqlserver_backend_single.transaction_manager
        tx_manager.isolation_level = IsolationLevel.READ_COMMITTED

        with sqlserver_backend_single.transaction():
            sqlserver_backend_single.execute(
                "INSERT INTO test_isolation_table (name, amount) VALUES (?, ?)",
                ("IsolationTest", Decimal("100.00"))
            )

        rows = sqlserver_backend_single.fetch_all("SELECT name FROM test_isolation_table")
        assert len(rows) == 1
        assert rows[0]["name"] == "IsolationTest"

    def test_set_repeatable_read_isolation_level(self, sqlserver_backend_single, test_table):
        """Test REPEATABLE READ isolation level."""
        tx_manager = sqlserver_backend_single.transaction_manager
        tx_manager.isolation_level = IsolationLevel.REPEATABLE_READ

        with sqlserver_backend_single.transaction():
            sqlserver_backend_single.execute(
                "INSERT INTO test_isolation_table (name, amount) VALUES (?, ?)",
                ("RepeatableTest", Decimal("200.00"))
            )

        rows = sqlserver_backend_single.fetch_all("SELECT name FROM test_isolation_table")
        assert len(rows) == 1

    def test_set_serializable_isolation_level(self, sqlserver_backend_single, test_table):
        """Test SERIALIZABLE isolation level."""
        tx_manager = sqlserver_backend_single.transaction_manager
        tx_manager.isolation_level = IsolationLevel.SERIALIZABLE

        with sqlserver_backend_single.transaction():
            sqlserver_backend_single.execute(
                "INSERT INTO test_isolation_table (name, amount) VALUES (?, ?)",
                ("SerializableTest", Decimal("300.00"))
            )

        rows = sqlserver_backend_single.fetch_all("SELECT name FROM test_isolation_table")
        assert len(rows) == 1

    def test_set_read_uncommitted_isolation_level(self, sqlserver_backend_single, test_table):
        """Test READ UNCOMMITTED isolation level."""
        tx_manager = sqlserver_backend_single.transaction_manager
        tx_manager.isolation_level = IsolationLevel.READ_UNCOMMITTED

        with sqlserver_backend_single.transaction():
            sqlserver_backend_single.execute(
                "INSERT INTO test_isolation_table (name, amount) VALUES (?, ?)",
                ("ReadUncommittedTest", Decimal("400.00"))
            )

        rows = sqlserver_backend_single.fetch_all("SELECT name FROM test_isolation_table")
        assert len(rows) == 1

    def test_isolation_level_in_begin(self, sqlserver_backend_single, test_table):
        """Test setting isolation level in begin transaction."""
        tx_manager = sqlserver_backend_single.transaction_manager

        tx_manager.begin(isolation_level=IsolationLevel.READ_COMMITTED)

        sqlserver_backend_single.execute(
            "INSERT INTO test_isolation_table (name, amount) VALUES (?, ?)",
            ("BeginIsolation", Decimal("500.00"))
        )

        tx_manager.commit()

        rows = sqlserver_backend_single.fetch_all("SELECT name FROM test_isolation_table")
        assert len(rows) == 1

    def test_supports_isolation_level(self, sqlserver_backend_single, test_table):
        """Test that SQL Server supports isolation levels via SET statement."""
        dialect = sqlserver_backend_single.dialect
        assert dialect.supports_isolation_level_in_begin() is False
        assert len(dialect.ISOLATION_LEVEL_NAMES) > 0

    def test_dialect_claims_all_five_levels(self, sqlserver_dialect):
        """Five switches are on, and the suggestion lists every level."""
        assert sqlserver_dialect.supports_isolation_level_read_uncommitted() is True
        assert sqlserver_dialect.supports_isolation_level_read_committed() is True
        assert sqlserver_dialect.supports_isolation_level_repeatable_read() is True
        assert sqlserver_dialect.supports_isolation_level_serializable() is True
        assert sqlserver_dialect.supports_isolation_level_snapshot() is True

        suggestion = sqlserver_dialect.suggest_isolation_levels()
        assert suggestion.levels == CLAIMED_LEVELS
        for level in CLAIMED_LEVELS:
            assert suggestion.verdict(level) is IsolationVerdict.LISTED, level

    @pytest.mark.parametrize("level", CLAIMED_LEVELS)
    def test_level_is_accepted_and_applied(
        self, sqlserver_backend_single, test_table, level
    ):
        """Every claimed level reaches the session, and user data is readable.

        SNAPSHOT is enabled on the test database by ``reset_database``; reading
        the table under it is what would fail with error 3952 if it were not.
        """
        manager = sqlserver_backend_single.transaction_manager
        manager.isolation_level = level
        manager.begin()
        try:
            assert _session_isolation_code(sqlserver_backend_single) == (
                SESSION_LEVEL_CODES[level]
            )
            sqlserver_backend_single.fetch_all(
                "SELECT TOP 1 id FROM test_isolation_table"
            )
        finally:
            manager.rollback()

    def test_snapshot_requested_in_begin_is_applied(self, sqlserver_backend_single):
        """The explicit begin() argument maps SNAPSHOT too, not just the property."""
        manager = sqlserver_backend_single.transaction_manager
        manager.begin(isolation_level=IsolationLevel.SNAPSHOT)
        try:
            assert _session_isolation_code(sqlserver_backend_single) == 5
        finally:
            manager.rollback()

    def test_manager_refuses_a_level_the_dialect_does_not_claim(
        self, sqlserver_backend_single, monkeypatch
    ):
        """A level the switches exclude is refused, never downgraded."""
        manager = sqlserver_backend_single.transaction_manager
        monkeypatch.setattr(
            type(manager.dialect),
            "supports_isolation_level_read_committed",
            lambda self: False,
        )

        suggestion = manager.dialect.suggest_isolation_levels()
        assert IsolationLevel.READ_COMMITTED not in suggestion.levels
        assert IsolationLevel.SNAPSHOT in suggestion.levels

        with pytest.raises(UnsupportedIsolationLevelError) as setter_error:
            manager.isolation_level = IsolationLevel.READ_COMMITTED
        assert setter_error.value.isolation_level == "READ_COMMITTED"
        assert manager.isolation_level is None

        with pytest.raises(UnsupportedIsolationLevelError):
            manager.begin(isolation_level=IsolationLevel.READ_COMMITTED)

    def test_snapshot_without_database_option_fails_explicitly(
        self, sqlserver_backend_single
    ):
        """With ALLOW_SNAPSHOT_ISOLATION off, SNAPSHOT fails explicitly.

        SQL Server accepts the SET and BEGIN spelling either way, so the proof
        of no silent downgrade is the 3952 error at the first user-table access.
        A throw-away database keeps the directory's own database (which has the
        option on) untouched; the raw statements keep the failure out of the
        transaction manager, whose bookkeeping would otherwise outlive the
        server's automatic rollback.
        """
        from dataclasses import replace
        from uuid import uuid4

        base_config = sqlserver_backend_single.config
        database = f"test_snapshot_off_{uuid4().hex[:8]}"
        identifier = sqlserver_backend_single.dialect.format_identifier(database)
        backend_class = type(sqlserver_backend_single)
        master = backend_class(
            connection_config=replace(base_config, database="master")
        )
        target = backend_class(
            connection_config=replace(base_config, database=database)
        )
        master.connect()
        try:
            master.execute(
                f"CREATE DATABASE {identifier}", (), options=DDL_OPTIONS
            )
            target.connect()
            target.execute("CREATE TABLE dbo.snapshot_probe (id INT)")
            target.execute("SET TRANSACTION ISOLATION LEVEL SNAPSHOT")
            target.execute("BEGIN TRANSACTION")
            with pytest.raises(
                DatabaseError, match="snapshot isolation is not allowed"
            ) as server_error:
                target.fetch_all("SELECT TOP 1 id FROM dbo.snapshot_probe")
            assert server_error.value.driver_code == 3952
        finally:
            target.disconnect()
            try:
                master.execute(
                    f"ALTER DATABASE {identifier} "
                    "SET SINGLE_USER WITH ROLLBACK IMMEDIATE",
                    (),
                    options=DDL_OPTIONS,
                )
            except DatabaseError:
                pass
            master.execute(
                f"DROP DATABASE IF EXISTS {identifier}", (), options=DDL_OPTIONS
            )
            master.disconnect()


class TestAsyncTransactionIsolation:
    """Asynchronous transaction isolation level tests."""

    @pytest_asyncio.fixture
    async def async_test_table(self, async_sqlserver_backend_single):
        """Create a test table."""
        await async_sqlserver_backend_single.execute("DROP TABLE IF EXISTS test_isolation_table")
        await async_sqlserver_backend_single.execute("""
            CREATE TABLE test_isolation_table (
                id INT IDENTITY(1,1) PRIMARY KEY,
                name NVARCHAR(255),
                amount DECIMAL(10, 2)
            )
        """)
        yield "test_isolation_table"
        await async_sqlserver_backend_single.execute("DROP TABLE IF EXISTS test_isolation_table")

    @pytest.mark.asyncio
    async def test_async_set_isolation_level_before_transaction(self, async_sqlserver_backend_single, async_test_table):
        """Test async setting isolation level before starting a transaction."""
        tx_manager = async_sqlserver_backend_single.transaction_manager
        tx_manager.isolation_level = IsolationLevel.READ_COMMITTED

        async with async_sqlserver_backend_single.transaction():
            await async_sqlserver_backend_single.execute(
                "INSERT INTO test_isolation_table (name, amount) VALUES (?, ?)",
                ("IsolationTest", Decimal("100.00"))
            )

        rows = await async_sqlserver_backend_single.fetch_all("SELECT name FROM test_isolation_table")
        assert len(rows) == 1
        assert rows[0]["name"] == "IsolationTest"

    @pytest.mark.asyncio
    async def test_async_set_serializable_isolation_level(self, async_sqlserver_backend_single, async_test_table):
        """Test async SERIALIZABLE isolation level."""
        tx_manager = async_sqlserver_backend_single.transaction_manager
        tx_manager.isolation_level = IsolationLevel.SERIALIZABLE

        async with async_sqlserver_backend_single.transaction():
            await async_sqlserver_backend_single.execute(
                "INSERT INTO test_isolation_table (name, amount) VALUES (?, ?)",
                ("SerializableTest", Decimal("300.00"))
            )

        rows = await async_sqlserver_backend_single.fetch_all("SELECT name FROM test_isolation_table")
        assert len(rows) == 1

    @pytest.mark.asyncio
    async def test_async_isolation_level_in_begin(self, async_sqlserver_backend_single, async_test_table):
        """Test async setting isolation level in begin transaction."""
        tx_manager = async_sqlserver_backend_single.transaction_manager

        await tx_manager.begin(isolation_level=IsolationLevel.READ_COMMITTED)

        await async_sqlserver_backend_single.execute(
            "INSERT INTO test_isolation_table (name, amount) VALUES (?, ?)",
            ("BeginIsolation", Decimal("500.00"))
        )

        await tx_manager.commit()

        rows = await async_sqlserver_backend_single.fetch_all("SELECT name FROM test_isolation_table")
        assert len(rows) == 1

    @pytest.mark.asyncio
    async def test_async_snapshot_level_is_accepted_and_applied(
        self, async_sqlserver_backend_single, async_test_table
    ):
        """The async path maps SNAPSHOT as well, and is not silently downgraded."""
        tx_manager = async_sqlserver_backend_single.transaction_manager
        await tx_manager.begin(isolation_level=IsolationLevel.SNAPSHOT)
        try:
            rows = await async_sqlserver_backend_single.fetch_all(
                "SELECT transaction_isolation_level FROM sys.dm_exec_sessions "
                "WHERE session_id = @@SPID"
            )
            assert int(rows[0]["transaction_isolation_level"]) == 5
            await async_sqlserver_backend_single.fetch_all(
                "SELECT TOP 1 id FROM test_isolation_table"
            )
        finally:
            await tx_manager.rollback()
