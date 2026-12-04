# tests/rhosocial/activerecord_sqlserver_test/feature/backend/execute/dml_update_delete/test_lock_errors.py
"""Real-server lock failures must surface as lock errors, never as "row gone".

Three facts are pinned here:

* A lock-wait timeout (native error 1222) on a blocked ``UPDLOCK`` read maps to
  :class:`LockError` with the driver code and ``transient=True`` preserved.
* A deadlock victim (native error 1205) maps to :class:`DeadlockError`.
* A lock failure during ActiveRecord's delete pre-read (the ``FOLLOW_UP
  BEFORE_WRITE, lock=ROW`` plan) propagates as :class:`LockError`; it can never
  be reported as ``0`` affected rows or as a stored snapshot. "The row is
  locked" is not "the row is gone".

Each test uses two independent backend instances against the same database,
sets ``LOCK_TIMEOUT`` on the session that must wait, and releases every
transaction/connection in ``finally``.
"""

import threading
import time
from typing import Annotated, Optional

import pytest
from rhosocial.activerecord.backend.errors import DeadlockError, LockError, RecordNotFound
from rhosocial.activerecord.backend.impl.sqlserver.backend import SQLServerBackend
from rhosocial.activerecord.backend.suggestion import (
    DMLReturningSuggestion,
    FollowUpKeySource,
    FollowUpLock,
    FollowUpReadPlan,
    FollowUpTiming,
    ReturningColumns,
    ReturningConsistency,
    ReturningMechanism,
    ReturningResult,
    ReturningScope,
    ReturningValueType,
)
from rhosocial.activerecord.base.fields import UseFieldGenerator
from rhosocial.activerecord.model import ActiveRecord

LOCK_TABLE = "dml_lock_failure_rows"
DELETE_TABLE = "dml_delete_lock_probe"


def _second_backend(backend: SQLServerBackend) -> SQLServerBackend:
    """Open an independent connection to the same database."""
    other = SQLServerBackend(connection_config=backend.config)
    other.connect()
    return other


def _release(backend: SQLServerBackend) -> None:
    """Drop a backend's transaction and connection without masking a failure.

    A deadlock victim's server-side transaction is already gone, so its
    ``ROLLBACK`` is refused; the connection is then closed directly instead of
    trusting the transaction manager's bookkeeping.
    """
    try:
        if backend.transaction_manager.is_active:
            backend.transaction_manager.rollback()
    except Exception:
        pass
    try:
        if backend._connection is not None:
            backend._connection.close()
    except Exception:
        pass
    backend._connection = None


@pytest.fixture
def lock_table(sqlserver_backend_single):
    """Two rows to lock, created on a separate DDL connection."""
    ddl = SQLServerBackend(connection_config=sqlserver_backend_single.config)
    ddl.connect()
    try:
        ddl.execute(f"DROP TABLE IF EXISTS {LOCK_TABLE}")
        ddl.execute(f"CREATE TABLE {LOCK_TABLE} (id INT PRIMARY KEY, val INT)")
        ddl.execute(f"INSERT INTO {LOCK_TABLE} VALUES (1, 10), (2, 20)")
        yield LOCK_TABLE
        ddl.execute(f"DROP TABLE IF EXISTS {LOCK_TABLE}")
    finally:
        ddl.disconnect()


class DeleteProbe(ActiveRecord):
    """The row whose locked delete pre-read is exercised."""

    __primary_key__ = "id"

    id: Annotated[
        Optional[int],
        UseFieldGenerator(before_insert=lambda self: getattr(self, self.primary_key(), None)),
    ] = None
    val: Optional[int] = None

    @classmethod
    def table_name(cls) -> str:
        return DELETE_TABLE


@pytest.fixture
def delete_probe(sqlserver_backend_single):
    """A model class bound to its own connection, over a two-row table."""
    ddl = SQLServerBackend(connection_config=sqlserver_backend_single.config)
    ddl.connect()
    try:
        ddl.execute(f"DROP TABLE IF EXISTS {DELETE_TABLE}")
        ddl.execute(f"CREATE TABLE {DELETE_TABLE} (id INT PRIMARY KEY, val INT)")
        ddl.execute(f"INSERT INTO {DELETE_TABLE} VALUES (1, 10), (2, 20)")
        DeleteProbe.configure(sqlserver_backend_single.config, SQLServerBackend)
        yield DeleteProbe
        DeleteProbe.backend().disconnect()
        ddl.execute(f"DROP TABLE IF EXISTS {DELETE_TABLE}")
    finally:
        ddl.disconnect()


def _follow_up_before_write_plan() -> DMLReturningSuggestion:
    """The recipe that makes the delete path pre-read under a row lock."""
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.FOLLOW_UP,
        result=ReturningResult.ROW,
        columns=ReturningColumns.ANY,
        value_type=ReturningValueType.ANY,
        scope=ReturningScope.SINGLE,
        consistency=ReturningConsistency.SAME_TRANSACTION,
        follow_up=FollowUpReadPlan(
            timing=FollowUpTiming.BEFORE_WRITE,
            key_source=FollowUpKeySource.PRIMARY_KEY,
            columns=ReturningColumns.ANY,
            scope=ReturningScope.SINGLE,
            consistency=ReturningConsistency.SAME_TRANSACTION,
            lock=FollowUpLock.ROW,
        ),
    )


class TestLockWaitTimeout:
    """A waited-out ``UPDLOCK`` read is a lock error, not an empty result."""

    def test_lock_timeout_is_lock_error(self, sqlserver_backend_single, lock_table):
        holder = sqlserver_backend_single
        waiter = _second_backend(holder)
        try:
            waiter.set_lock_timeout(1000)

            holder.transaction_manager.begin()
            holder.execute(f"UPDATE {LOCK_TABLE} SET val = val + 0 WHERE id = 1")

            with pytest.raises(LockError) as info:
                # ``fetch_one`` would answer ``None`` for an empty result; a
                # blocked read must raise instead, never look like "no row".
                waiter.fetch_one(
                    f"SELECT id, val FROM {LOCK_TABLE} WITH (UPDLOCK, ROWLOCK) WHERE id = 1"
                )
            error = info.value
        finally:
            try:
                if holder.transaction_manager.is_active:
                    holder.transaction_manager.rollback()
            except Exception:
                pass
            waiter.disconnect()

        assert not isinstance(error, RecordNotFound)
        assert not isinstance(error, DeadlockError)
        assert error.driver_code == 1222
        assert error.transient is True
        assert error.retryable is True
        assert "lock" in str(error).lower()

        # The wait failed; the row itself was never removed.
        row = holder.fetch_one(f"SELECT id, val FROM {LOCK_TABLE} WHERE id = 1")
        assert row is not None
        assert row["id"] == 1


class TestDeadlockVictim:
    """A deadlock victim is a transient ``DeadlockError`` carrying 1205."""

    def test_deadlock_victim_is_deadlock_error(self, sqlserver_backend_single, lock_table):
        low_priority = _second_backend(sqlserver_backend_single)
        normal_priority = _second_backend(sqlserver_backend_single)
        victim = {}
        try:
            # ``LOW`` makes the victim predictable across server versions.
            low_priority.set_deadlock_priority("LOW")
            low_priority.transaction_manager.begin()
            low_priority.execute(f"UPDATE {LOCK_TABLE} SET val = val + 1 WHERE id = 1")

            normal_priority.transaction_manager.begin()
            normal_priority.execute(f"UPDATE {LOCK_TABLE} SET val = val + 1 WHERE id = 2")

            def wait_for_other_row():
                try:
                    low_priority.execute(f"UPDATE {LOCK_TABLE} SET val = val + 1 WHERE id = 2")
                except Exception as exc:  # noqa: BLE001 - the error is the assertion subject
                    victim["error"] = exc

            waiter = threading.Thread(target=wait_for_other_row, daemon=True)
            waiter.start()
            time.sleep(0.2)

            # This second half of the cycle lets the monitor pick the victim;
            # once it does, this statement completes.
            normal_priority.execute(f"UPDATE {LOCK_TABLE} SET val = val + 1 WHERE id = 1")

            waiter.join(20)
            assert not waiter.is_alive()
        finally:
            _release(low_priority)
            _release(normal_priority)

        error = victim.get("error")
        assert error is not None
        assert not isinstance(error, RecordNotFound)
        assert isinstance(error, DeadlockError)
        assert error.driver_code == 1205
        assert error.transient is True
        assert "deadlock" in str(error).lower()


class TestActiveRecordDeletePreRead:
    """A locked pre-read never reads as a completed delete."""

    def test_locked_pre_read_raises_lock_error(
        self, sqlserver_backend_single, delete_probe, monkeypatch
    ):
        model_class = delete_probe
        backend = model_class.backend()
        blocker = _second_backend(sqlserver_backend_single)
        try:
            blocker.transaction_manager.begin()
            blocker.execute(f"UPDATE {DELETE_TABLE} SET val = val + 1 WHERE id = 1")
            backend.set_lock_timeout(1000)

            # Stub the dialect class: some backends expose a fresh dialect
            # object per access, so the call the model makes must be replaced
            # where the class lookup lands.
            monkeypatch.setattr(
                type(backend.dialect),
                "suggest_dml_returning",
                lambda self, request: _follow_up_before_write_plan(),
            )

            record = model_class.find_one(1)
            assert record is not None

            with pytest.raises(LockError) as info:
                record.delete(keep_snapshot=True)
            error = info.value

            assert not isinstance(error, RecordNotFound)
            assert error.driver_code == 1222
            assert error.transient is True

            # Neither the count nor the snapshot may pretend the row is gone.
            assert record.deleted_snapshot is None
            assert model_class.query().count() == 2
            assert model_class.find_one(1) is not None
        finally:
            try:
                if blocker.transaction_manager.is_active:
                    blocker.transaction_manager.rollback()
            except Exception:
                pass
            blocker.disconnect()
            backend.set_lock_timeout(-1)
