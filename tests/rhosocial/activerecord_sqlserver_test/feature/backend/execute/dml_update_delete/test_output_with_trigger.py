# tests/rhosocial/activerecord_sqlserver_test/feature/backend/execute/dml_update_delete/test_output_with_trigger.py
"""A triggered table refuses a bare ``OUTPUT`` clause; the failure is explicit.

SQL Server error 334: "The target table ... of the DML statement cannot have
any enabled triggers if the statement contains an OUTPUT clause without INTO".
The backend's returning path renders ``OUTPUT DELETED.<col>`` (no ``INTO``), so
a delete that asks for returned columns against a trigger-enabled table must
fail loudly. The one thing it may never do is report success while dropping the
returned rows -- the delete would then look like "row gone" to the caller.

The tests assert both halves of that contract:

* with the trigger enabled, the returning delete raises a typed ``QueryError``
  carrying native code 334, and the row is still in the table;
* with the same trigger disabled, the identical returning delete succeeds and
  hands the row back -- proving the trigger (not the returning mechanism) is
  what stands between the two outcomes.
"""

from typing import Annotated, Optional

import pytest
from rhosocial.activerecord.backend.errors import QueryError, RecordNotFound
from rhosocial.activerecord.backend.expression import (
    Column,
    ComparisonPredicate,
    Parameter,
)
from rhosocial.activerecord.backend.impl.sqlserver.backend import SQLServerBackend
from rhosocial.activerecord.backend.options import DeleteOptions
from rhosocial.activerecord.base.fields import UseFieldGenerator
from rhosocial.activerecord.model import ActiveRecord

TABLE = "dml_output_trigger_rows"
TRIGGER = "trg_dml_output_trigger_rows"


class TriggerRow(ActiveRecord):
    """The model whose ``keep_snapshot`` delete asks the DML path for rows."""

    __primary_key__ = "id"

    id: Annotated[
        Optional[int],
        UseFieldGenerator(before_insert=lambda self: getattr(self, self.primary_key(), None)),
    ] = None
    val: Optional[int] = None

    @classmethod
    def table_name(cls) -> str:
        return TABLE


def _pk_where(dialect, value):
    return ComparisonPredicate(dialect, "=", Column(dialect, "id"), Parameter(dialect, value))


@pytest.fixture
def triggered_table(sqlserver_backend_single):
    """Create the table, its AFTER DELETE trigger, and three rows."""
    ddl = SQLServerBackend(connection_config=sqlserver_backend_single.config)
    ddl.connect()
    try:
        ddl.execute(f"DROP TABLE IF EXISTS {TABLE}")
        ddl.execute(f"CREATE TABLE {TABLE} (id INT PRIMARY KEY, val INT)")
        ddl.execute(f"INSERT INTO {TABLE} VALUES (1, 10), (2, 20), (3, 30)")
        ddl.execute(
            f"CREATE TRIGGER {TRIGGER} ON {TABLE} AFTER DELETE AS BEGIN SET NOCOUNT ON; END"
        )
        yield TABLE
        ddl.execute(f"DROP TABLE IF EXISTS {TABLE}")
    finally:
        ddl.disconnect()


class TestBareOutputOnTriggeredTable:
    def test_returning_delete_raises_native_334(self, sqlserver_backend_single, triggered_table):
        backend = sqlserver_backend_single
        with pytest.raises(QueryError) as info:
            backend.delete(
                DeleteOptions(
                    table=TABLE,
                    where=_pk_where(backend.dialect, 1),
                    returning_columns=["id", "val"],
                )
            )
        error = info.value

        assert not isinstance(error, RecordNotFound)
        assert error.driver_code == 334
        message = str(error).lower()
        assert "output" in message
        assert "trigger" in message or "into" in message

        # The statement was refused, not half-applied: the row is still there.
        assert backend.fetch_one(f"SELECT id, val FROM {TABLE} WHERE id = 1") is not None

    def test_model_keep_snapshot_raises_native_334(self, sqlserver_backend_single, triggered_table):
        TriggerRow.configure(sqlserver_backend_single.config, SQLServerBackend)
        try:
            record = TriggerRow.find_one(2)
            assert record is not None

            with pytest.raises(QueryError) as info:
                record.delete(keep_snapshot=True)
            error = info.value

            assert error.driver_code == 334
            # No snapshot was fabricated from an empty returned-row list.
            assert record.deleted_snapshot is None
            assert TriggerRow.find_one(2) is not None
        finally:
            TriggerRow.backend().disconnect()

    def test_disabled_trigger_lets_the_returning_delete_through(
        self, sqlserver_backend_single, triggered_table
    ):
        backend = sqlserver_backend_single
        backend.execute(f"ALTER TABLE {TABLE} DISABLE TRIGGER {TRIGGER}")
        try:
            result = backend.delete(
                DeleteOptions(
                    table=TABLE,
                    where=_pk_where(backend.dialect, 3),
                    returning_columns=["id", "val"],
                )
            )
        finally:
            backend.execute(f"ALTER TABLE {TABLE} ENABLE TRIGGER {TRIGGER}")

        assert result.affected_rows == 1
        assert result.data == [{"id": 3, "val": 30}]
        assert backend.fetch_one(f"SELECT id FROM {TABLE} WHERE id = 3") is None
