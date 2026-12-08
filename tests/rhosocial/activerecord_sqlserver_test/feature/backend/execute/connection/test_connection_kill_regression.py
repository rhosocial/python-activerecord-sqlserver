# tests/rhosocial/activerecord_sqlserver_test/feature/backend/execute/connection/test_connection_kill_regression.py
"""Live regression for the SQL Server reconnect guards, driven by ``KILL``.

A second (admin) connection kills the backend's session with ``KILL <spid>``
and the test observes what the backend does next:

- killed mid-transaction: the next statement must refuse to reconnect
  (``ConnectionLostError``) instead of silently opening a second session
  whose statements run outside the caller's transaction; after the abort the
  table holds nothing;
- killed while idle: the next statement (or ``ping``) reconnects and works.

The scratch table is uniquely named and dropped afterwards. The tests use
``ar_partition_regression`` (the database the partition regression examples
run against) and are skipped when it -- or the server -- is absent.
"""

import time
import uuid

import pytest

from rhosocial.activerecord.backend.errors import ConnectionLostError
from rhosocial.activerecord.backend.impl.sqlserver.backend import SQLServerBackend
from rhosocial.activerecord.backend.impl.sqlserver.config import SQLServerConnectionConfig
from support.sqlserver import SCENARIOS, scenario

REGRESSION_DATABASE = "ar_partition_regression"


def _server() -> dict:
    server = dict(scenario(SCENARIOS[0]).server)
    # The scenario already carries its autocommit default; each caller below
    # chooses it explicitly, so drop the duplicate keyword.
    server.pop("autocommit", None)
    return server


def _config(database: str, autocommit: bool) -> SQLServerConnectionConfig:
    return SQLServerConnectionConfig(
        **_server(), database=database, autocommit=autocommit
    )


def _admin_backend() -> SQLServerBackend:
    """A connection that can issue ``KILL`` (autocommit, server-level db)."""
    backend = SQLServerBackend(connection_config=_config("master", autocommit=True))
    backend.connect()
    return backend


def _wait_until_dead(backend: SQLServerBackend, timeout: float = 10.0) -> bool:
    """Wait until a liveness probe on ``backend`` fails (KILL is async)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if backend.ping(reconnect=False) is False:
                return True
        except Exception:  # noqa: BLE001 - any failure means the session is gone
            return True
        time.sleep(0.2)
    return False


@pytest.fixture(scope="module")
def server_config() -> dict:
    """The scenario's server parameters, skipped when unusable."""
    server = _server()
    probe = SQLServerBackend(
        connection_config=SQLServerConnectionConfig(
            **server, database="master", autocommit=True
        )
    )
    try:
        probe.connect()
    except Exception as exc:  # noqa: BLE001 - no server: skip the live tests
        pytest.skip(f"SQL Server is unavailable: {exc}")
    try:
        present = probe.execute(
            "SELECT name FROM sys.databases WHERE name = ?",
            (REGRESSION_DATABASE,),
        ).data
    finally:
        probe.disconnect()
    if not present:
        pytest.skip(f"{REGRESSION_DATABASE} does not exist on this instance")
    return server


@pytest.fixture
def scratch_table(server_config):
    """A uniquely named table in the regression database, dropped afterwards."""
    table = f"ar_reconnect_kill_{uuid.uuid4().hex[:8]}"
    admin = SQLServerBackend(
        connection_config=SQLServerConnectionConfig(
            **server_config, database=REGRESSION_DATABASE, autocommit=True
        )
    )
    admin.connect()
    admin.execute(f"CREATE TABLE {table} (id INT PRIMARY KEY, note NVARCHAR(50))")
    try:
        yield table, admin
    finally:
        try:
            admin.execute(f"DROP TABLE IF EXISTS {table}")
        finally:
            admin.disconnect()


@pytest.fixture
def backend(server_config):
    backend = SQLServerBackend(
        connection_config=SQLServerConnectionConfig(
            **server_config, database=REGRESSION_DATABASE, autocommit=False
        )
    )
    backend.connect()
    try:
        yield backend
    finally:
        if backend._connection is not None:
            backend.disconnect()


class TestMidTransactionKill:
    def test_kill_mid_transaction_refuses_reconnect_and_commits_nothing(
        self, backend, scratch_table
    ):
        table, admin = scratch_table

        backend.begin_transaction()
        backend.execute(f"INSERT INTO {table} (id, note) VALUES (1, 'before-kill')")
        spid = backend.execute("SELECT @@SPID AS spid").data[0]["spid"]

        admin.execute(f"KILL {spid}")
        assert _wait_until_dead(backend), "the killed session stayed usable"

        with pytest.raises(ConnectionLostError):
            backend.execute(f"INSERT INTO {table} (id, note) VALUES (2, 'after-kill')")

        # The transaction still owns the dead connection: abort it.
        try:
            backend.rollback_transaction()
        except Exception:  # noqa: BLE001 - a dead session may fail to roll back
            pass
        backend.disconnect()

        rows = admin.execute(f"SELECT COUNT(*) AS c FROM {table}").data[0]["c"]
        assert rows == 0, "the post-kill statement escaped the aborted transaction"


class TestIdleKill:
    def test_kill_when_idle_reconnects_on_execute(self, backend):
        old_connection = backend._connection
        old_spid = backend.execute("SELECT @@SPID AS spid").data[0]["spid"]
        admin = _admin_backend()
        try:
            admin.execute(f"KILL {old_spid}")
        finally:
            admin.disconnect()
        assert _wait_until_dead(backend), "the killed session stayed usable"

        assert backend.execute("SELECT 1 AS value").data[0]["value"] == 1

        # SQL Server may hand the same SPID to the new session, so the proof
        # of a reconnect is that the connection object was replaced.
        assert backend._connection is not old_connection

    def test_kill_when_idle_reconnects_on_ping(self, backend):
        old_connection = backend._connection
        old_spid = backend.execute("SELECT @@SPID AS spid").data[0]["spid"]
        admin = _admin_backend()
        try:
            admin.execute(f"KILL {old_spid}")
        finally:
            admin.disconnect()
        assert _wait_until_dead(backend), "the killed session stayed usable"

        assert backend.ping(reconnect=True) is True

        assert backend._connection is not old_connection
        assert backend.execute("SELECT 1 AS value").data[0]["value"] == 1
