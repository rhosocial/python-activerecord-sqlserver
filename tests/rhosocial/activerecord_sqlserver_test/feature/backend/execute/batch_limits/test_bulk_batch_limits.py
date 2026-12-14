# tests/rhosocial/activerecord_sqlserver_test/feature/backend/execute/batch_limits/test_bulk_batch_limits.py
"""A bulk write is chunked at the backend's own batch answer.

The suggestion is stubbed to a small parameter cap so a handful of rows is
enough to observe the chunk boundaries. Each statement must carry at most the
stubbed number of parameters, the last chunk catches the remainder, and the
per-chunk bookkeeping (identity keys for bulk create, the deleted-row
snapshot for bulk delete) still reaches every record.

One test leaves the suggestion alone: a batch computed exactly at the declared
ceiling must succeed, proving the number is usable rather than merely
documented.
"""

from typing import Optional

import pytest
from rhosocial.activerecord.backend.suggestion import (
    BatchLimitsSuggestion,
    BatchOperationKind,
)
from rhosocial.activerecord.field import IntegerPKMixin
from rhosocial.activerecord.model import ActiveRecord

from rhosocial.activerecord.backend.impl.sqlserver.backend import SQLServerBackend

TABLE = "bulk_batch_limit_rows"


class BatchLimitRow(IntegerPKMixin, ActiveRecord):
    """Three writable columns plus an identity key the server generates."""

    name: Optional[str] = None
    value: Optional[int] = None
    note: Optional[str] = None

    @classmethod
    def table_name(cls) -> str:
        return TABLE


@pytest.fixture
def batch_table(sqlserver_backend_single):
    """Create the table on a separate DDL connection."""
    ddl = SQLServerBackend(connection_config=sqlserver_backend_single.config)
    ddl.connect()
    try:
        ddl.execute(f"DROP TABLE IF EXISTS {TABLE}")
        ddl.execute(
            f"CREATE TABLE {TABLE} ("
            "id INT IDENTITY(1,1) PRIMARY KEY, "
            "name NVARCHAR(64), "
            "value INT, "
            "note NVARCHAR(64)"
            ")"
        )
        yield TABLE
        ddl.execute(f"DROP TABLE IF EXISTS {TABLE}")
    finally:
        ddl.disconnect()


@pytest.fixture
def batch_model(sqlserver_backend_single, batch_table):
    BatchLimitRow.configure(sqlserver_backend_single.config, SQLServerBackend)
    yield BatchLimitRow
    BatchLimitRow.backend().disconnect()


def _stub_limits(monkeypatch, model, max_parameters):
    """Cap the batch on the dialect class, as a backend cap would.

    The stub keeps the typed request the framework asks with, so each test can
    assert which operation and parameter width the batch was sized for.
    """
    dialect = model.backend().dialect
    requests = []

    def suggest(self, request=None):
        requests.append(request)
        return BatchLimitsSuggestion(max_parameters=max_parameters)

    monkeypatch.setattr(type(dialect), "suggest_batch_limits", suggest)
    return requests


def _sizing_requests(requests):
    """The batch-sizing requests, excluding execution's statement-scale checks.

    Every executed statement also asks for statement-scale advice, carrying the
    rendered SQL length. Batch sizing runs before anything is rendered, so its
    request is the one without a SQL length.
    """
    return [request for request in requests if request is not None and request.sql_length is None]


class TestBulkCreateChunking:
    def test_rows_are_chunked_at_the_parameter_limit(self, batch_model, monkeypatch):
        # Three columns per row (the generated id is not sent), a cap of six:
        # two rows per statement.
        requests = _stub_limits(monkeypatch, batch_model, 6)

        backend = batch_model.backend()
        calls = []
        original = backend.bulk_insert

        def counting(options):
            calls.append(len(options.rows))
            return original(options)

        monkeypatch.setattr(backend, "bulk_insert", counting)

        records = [batch_model(name=f"row-{i}", value=i, note=f"n-{i}") for i in range(5)]
        batch_model.bulk_create(records)

        assert calls == [2, 2, 1]
        sizing = _sizing_requests(requests)
        assert [(request.operation, request.parameters_per_row) for request in sizing] == [
            (BatchOperationKind.INSERT, 3)
        ]
        assert [record.name for record in records] == [f"row-{i}" for i in range(5)]
        assert all(record.id is not None for record in records)


class TestDeclaredCeiling:
    def test_a_batch_at_the_ceiling_fits_one_statement(self, batch_model, monkeypatch):
        # 2097 parameters divided by three columns per row is 699 rows, and
        # 699 rows * 3 columns is exactly the declared cap.
        limits = batch_model.backend().dialect.suggest_batch_limits()
        rows = limits.rows_per_batch(3)
        assert rows == 699

        backend = batch_model.backend()
        calls = []
        original = backend.bulk_insert

        def counting(options):
            calls.append(len(options.rows))
            return original(options)

        monkeypatch.setattr(backend, "bulk_insert", counting)

        records = [batch_model(name=f"row-{i}", value=i, note=f"n-{i}") for i in range(rows)]
        batch_model.bulk_create(records)

        assert calls == [rows]
        assert all(record.id is not None for record in records)
        assert batch_model.query().count() == rows


class TestBulkDeleteChunking:
    def test_chunks_keep_one_snapshot_per_record(self, batch_model, monkeypatch):
        # One key parameter per row, a cap of two: two rows per statement.
        requests = _stub_limits(monkeypatch, batch_model, 2)

        backend = batch_model.backend()
        calls = []
        original = backend.delete

        def counting(options):
            calls.append(1)
            return original(options)

        monkeypatch.setattr(backend, "delete", counting)

        records = [batch_model(name=f"row-{i}", value=i) for i in range(5)]
        for record in records:
            record.save()

        affected = batch_model.bulk_delete(records, keep_snapshot=True)

        assert affected == 5
        assert len(calls) == 3
        sizing = _sizing_requests(requests)
        assert [(request.operation, request.parameters_per_row) for request in sizing] == [
            (BatchOperationKind.DELETE, 1)
        ]
        assert all(record.deleted_snapshot is not None for record in records)
        assert [record.deleted_snapshot.fields["name"] for record in records] == [
            f"row-{i}" for i in range(5)
        ]
