# tests/rhosocial/activerecord_sqlserver_test/feature/backend/execute/dml_update_delete/test_returning_rowcount.py
"""Returned rows decide the affected count, not the driver's ``rowcount``.

With ``SET NOCOUNT ON`` (or with an ``OUTPUT`` clause in the statement) the
ODBC driver can report ``cursor.rowcount == -1`` because SQL Server suppressed
the DONE count. A ``DELETE ... OUTPUT`` therefore has to be counted from the
rows it actually returned: an unmodified ``-1`` (or an empty-result ``0``) would
make a real delete look like "nothing happened".

The backend's result builder already counts returned rows when the execution
processes a result set; these tests pin that behaviour on a real server in
both session modes, for the backend DML path and for the model's
``keep_snapshot=True`` path.
"""

from typing import Annotated, Optional

import pytest
from rhosocial.activerecord.backend.expression import (
    Column,
    ComparisonPredicate,
    Parameter,
)
from rhosocial.activerecord.backend.impl.sqlserver.backend import SQLServerBackend
from rhosocial.activerecord.backend.options import DeleteOptions
from rhosocial.activerecord.base.fields import UseFieldGenerator
from rhosocial.activerecord.model import ActiveRecord

TABLE = "dml_returning_rowcount_rows"


class CountedRow(ActiveRecord):
    """The model whose delete hands rows back through ``OUTPUT``."""

    __primary_key__ = "id"

    id: Annotated[
        Optional[int],
        UseFieldGenerator(before_insert=lambda self: getattr(self, self.primary_key(), None)),
    ] = None
    val: Optional[int] = None

    @classmethod
    def table_name(cls) -> str:
        return TABLE


def _compare(dialect, column: str, operator: str, value):
    return ComparisonPredicate(
        dialect, operator, Column(dialect, column), Parameter(dialect, value)
    )


@pytest.fixture
def counted_table(sqlserver_backend_single):
    """Four rows, created on a separate DDL connection."""
    ddl = SQLServerBackend(connection_config=sqlserver_backend_single.config)
    ddl.connect()
    try:
        ddl.execute(f"DROP TABLE IF EXISTS {TABLE}")
        ddl.execute(f"CREATE TABLE {TABLE} (id INT PRIMARY KEY, val INT)")
        ddl.execute(f"INSERT INTO {TABLE} VALUES (1, 10), (2, 20), (3, 30), (4, 40)")
        yield TABLE
        ddl.execute(f"DROP TABLE IF EXISTS {TABLE}")
    finally:
        ddl.disconnect()


class TestBackendReturningCount:
    @pytest.mark.parametrize("nocount", [True, False], ids=["nocount_on", "nocount_off"])
    def test_single_row_delete_is_counted(self, sqlserver_backend_single, counted_table, nocount):
        backend = sqlserver_backend_single
        backend.set_nocount(nocount)
        try:
            result = backend.delete(
                DeleteOptions(
                    table=TABLE,
                    where=_compare(backend.dialect, "id", "=", 1),
                    returning_columns=["id", "val"],
                )
            )
        finally:
            backend.set_nocount(False)

        assert result.affected_rows == 1
        assert result.affected_rows == len(result.data or [])
        assert result.data == [{"id": 1, "val": 10}]

    def test_multi_row_delete_is_counted_under_nocount(
        self, sqlserver_backend_single, counted_table
    ):
        backend = sqlserver_backend_single
        backend.set_nocount(True)
        try:
            result = backend.delete(
                DeleteOptions(
                    table=TABLE,
                    where=_compare(backend.dialect, "id", ">=", 2),
                    returning_columns=["id", "val"],
                )
            )
        finally:
            backend.set_nocount(False)

        assert result.affected_rows == 3
        assert result.affected_rows == len(result.data or [])
        assert sorted(row["id"] for row in result.data) == [2, 3, 4]


class TestModelReturningCount:
    def test_keep_snapshot_uses_the_returned_rows(self, sqlserver_backend_single, counted_table):
        CountedRow.configure(sqlserver_backend_single.config, SQLServerBackend)
        try:
            backend = CountedRow.backend()
            backend.set_nocount(True)
            try:
                record = CountedRow.find_one(3)
                assert record is not None
                affected = record.delete(keep_snapshot=True)
            finally:
                backend.set_nocount(False)

            assert affected == 1
            assert record.deleted_snapshot is not None
            assert record.deleted_snapshot.fields["id"] == 3
            assert record.deleted_snapshot.fields["val"] == 30
            assert CountedRow.find_one(3) is None
        finally:
            CountedRow.backend().disconnect()
