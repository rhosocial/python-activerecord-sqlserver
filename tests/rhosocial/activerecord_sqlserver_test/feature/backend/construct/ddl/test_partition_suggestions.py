# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/ddl/test_partition_suggestions.py
"""SQL Server's per-operation partition suggestion contracts.

The implemented surface comes from the dialect's own protocols; there is no
test-side support list. A point is either absent (no method, resolution says
``implemented=False``) or answered with its operation-specific frozen value.
"""

import dataclasses

import pytest

from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect
from rhosocial.activerecord.backend.suggestion import (
    CreateTableRequest,
    DropTableRequest,
    PartitionOperation,
    PartitionRequest,
    PartitionStrategy,
    SuggestionAnswerStatus,
    SuggestionValueState,
)
from rhosocial.activerecord.backend.suggestion import definitions as suggestion_values
from rhosocial.activerecord.backend.suggestion import protocols as suggestion_protocols
from rhosocial.activerecord.migration.manager import TableMigrationManager


@pytest.fixture
def dialect():
    return SQLServerDialect(version=(2022, 0, 0))


def _suffix(operation):
    return "".join(part.capitalize() for part in operation.value.split("_"))


def _protocol(operation):
    return getattr(suggestion_protocols, f"Partition{_suffix(operation)}SuggestionSupport")


def _assert_invariants(answer):
    assert dataclasses.is_dataclass(answer)
    assert not hasattr(answer, "reason")
    if answer.state is SuggestionValueState.VALUED:
        assert answer.operations and answer.is_actionable
    else:
        assert answer.operations == () and not answer.is_actionable
    if answer.status is SuggestionAnswerStatus.REFUSED:
        assert answer.state is SuggestionValueState.ABSENT
        assert answer.alternatives
        assert all(isinstance(item, PartitionOperation) for item in answer.alternatives)


@pytest.mark.parametrize("operation", list(PartitionOperation), ids=lambda item: item.value)
def test_protocol_presence_and_resolution_agree(dialect, operation):
    method_name = f"suggest_partition_{operation.value}"
    offered = isinstance(dialect, _protocol(operation))
    assert offered == callable(getattr(dialect, method_name, None)), operation

    request = PartitionRequest(
        operation=operation, strategy=PartitionStrategy.RANGE, requested=()
    )
    resolution = TableMigrationManager.partition_suggestion_outcome(dialect, request)
    assert resolution.implemented is offered, operation
    if offered:
        assert type(resolution.answer) is getattr(
            suggestion_values, f"Partition{_suffix(operation)}Suggestion"
        )
        _assert_invariants(resolution.answer)
    else:
        assert resolution.answer is None, operation


def test_sqlserver_has_no_subpartition_maintenance_points(dialect):
    """SQL Server has no subpartitioning, so those points are structurally absent."""
    for operation in (
        PartitionOperation.SUB_ADD,
        PartitionOperation.SUB_DROP,
        PartitionOperation.SUB_SPLIT,
        PartitionOperation.SUB_MERGE,
        PartitionOperation.SUB_MOVE,
        PartitionOperation.SUB_EXCHANGE,
        PartitionOperation.SUB_COALESCE,
    ):
        assert not isinstance(dialect, _protocol(operation))
        assert not hasattr(dialect, f"suggest_partition_{operation.value}")


def test_create_and_drop_table_are_a_typed_pair(dialect):
    table = Table(dialect, "orders", schema_name="dbo")
    create = dialect.suggest_create_table(CreateTableRequest(table=table))
    assert create.inline is True

    drop = dialect.suggest_drop_table(DropTableRequest(table=table))
    assert drop.inline is True
    assert drop.statements[0].table is table
    assert drop.statements[0].table.schema_name == "dbo"


def test_lifecycle_requests_reject_bare_table_names():
    with pytest.raises(TypeError, match="Table reference"):
        CreateTableRequest(table="orders")
    with pytest.raises(TypeError, match="Table reference"):
        DropTableRequest(table="orders")
    with pytest.raises(TypeError, match="Table reference"):
        PartitionRequest.for_table_drop(PartitionStrategy.RANGE, table="orders")

def test_exchange_switches_a_partition_to_a_table(dialect):
    """SWITCH PARTITION is SQL Server's exchange mechanism."""
    source = Table(dialect, "orders", schema_name="dbo")
    target = Table(dialect, "archive", schema_name="dbo")
    request = PartitionRequest.for_exchange(
        PartitionStrategy.RANGE, table=source, names=("2",), target=(target,)
    )
    answer = dialect.suggest_partition_exchange(request)
    assert answer.state is SuggestionValueState.VALUED
    assert answer.operations[0].to_sql()[0] == (
        "ALTER TABLE [dbo].[orders] SWITCH PARTITION 2 TO [dbo].[archive]"
    )
