# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/explain/test_sqlserver_explain_contract.py
"""Offline tests for the EXPLAIN result type contract.

Core documents ``BaseExplainResult`` as the type every backend's EXPLAIN
answer is an instance of, and the ``ExplainIndexUsage`` protocol reads its
``rows`` through that shared shape. This backend's result was a plain
dataclass, so ``isinstance(result, BaseExplainResult)`` answered ``False``
and a consumer gated on the base type saw nothing at all.

What this file pins is the contract, not the plan semantics: the result is a
``BaseExplainResult`` subclass, its three required fields survive
construction, and the backend's own ``_parse_explain_result`` still produces
the same parsed rows from the same raw ones. Whether the plan should be
analysed for index usage is a separate design step (SQL Server answers XML)
and is deliberately not asserted here.
"""

from rhosocial.activerecord.backend.explain import BaseExplainResult
from rhosocial.activerecord.backend.impl.sqlserver.backend import SQLServerBackend
from rhosocial.activerecord.backend.impl.sqlserver.config import SQLServerConnectionConfig
from rhosocial.activerecord.backend.impl.sqlserver.explain import (
    SQLServerExplainResult,
    SQLServerExplainRow,
)


def make_backend(version=(16, 0, 0)) -> SQLServerBackend:
    config = SQLServerConnectionConfig(
        host="localhost",
        port=1433,
        database="master",
        username="sa",
        password="",
    )
    return SQLServerBackend(connection_config=config, version=version)


PROFILE_ROWS = [
    {
        "StmtText": "SELECT * FROM t",
        "Executes": 1,
        "Rows": 3,
        "EstimateRows": 100.0,
        "EstimateIO": 0.5,
        "EstimateCPU": 0.1,
        "TotalSubtreeCost": 1.5,
        "AvgRowSize": 100,
    },
    {
        "StmtText": "  |--Clustered Index Scan(OBJECT:([t]))",
        "Executes": 1,
        "Rows": 3,
        "EstimateRows": 100.0,
        "EstimateIO": 0.25,
        "EstimateCPU": 0.05,
        "TotalSubtreeCost": 1.0,
        "AvgRowSize": 100,
    },
]


class TestResultType:
    """The class itself, without a server or a plan."""

    def test_the_result_is_a_base_explain_result(self):
        result = SQLServerExplainResult(raw_rows=[], sql="SELECT * FROM t", duration=0.05)
        assert isinstance(result, BaseExplainResult)

    def test_the_base_fields_are_the_contract(self):
        result = SQLServerExplainResult(raw_rows=[{"a": 1}], sql="SELECT * FROM t", duration=0.05)
        assert result.raw_rows == [{"a": 1}]
        assert result.sql == "SELECT * FROM t"
        assert result.duration == 0.05

    def test_the_backend_specific_fields_default_to_empty(self):
        result = SQLServerExplainResult(raw_rows=[], sql="SELECT * FROM t", duration=0.05)
        assert result.rows == []
        assert result.xml_plan is None
        assert result.estimated_cost is None
        assert result.missing_indexes is None

    def test_the_rows_are_the_backend_rows(self):
        row = SQLServerExplainRow(stmt_text="SELECT * FROM t", total_subtree_cost=1.5)
        result = SQLServerExplainResult(
            raw_rows=[], sql="SELECT * FROM t", duration=0.05, rows=[row]
        )
        assert result.rows == [row]
        assert isinstance(result.rows[0], SQLServerExplainRow)


class TestParsingContract:
    """``_parse_explain_result`` answers the same rows, in the new type."""

    def test_a_profile_answer_becomes_the_typed_rows(self):
        result = make_backend()._parse_explain_result(PROFILE_ROWS, "SELECT * FROM t", 0.05)
        assert isinstance(result, BaseExplainResult)
        assert isinstance(result, SQLServerExplainResult)
        assert [row.stmt_text for row in result.rows] == [
            "SELECT * FROM t",
            "  |--Clustered Index Scan(OBJECT:([t]))",
        ]
        assert result.rows[0].execute_count == 1
        assert result.rows[0].rows == 3
        assert result.rows[1].total_subtree_cost == 1.0

    def test_an_already_typed_row_passes_through(self):
        typed = {
            "stmt_text": "SELECT",
            "rows": 0,
            "estimate_rows": 100.0,
            "estimate_io": 0.5,
            "estimate_cpu": 0.1,
            "total_subtree_cost": 1.5,
            "avg_row_size": 100,
        }
        result = make_backend()._parse_explain_result([typed], "SELECT * FROM t", 0.05)
        assert len(result.rows) == 1
        assert result.rows[0].stmt_text == "SELECT"
        assert result.rows[0].total_subtree_cost == 1.5

    def test_the_xml_plan_is_collected(self):
        result = make_backend()._parse_explain_result(
            PROFILE_ROWS + [{"Microsoft SQL Server 2005 XML Showplan": "<plan/>"}],
            "SELECT * FROM t",
            0.05,
        )
        assert result.xml_plan == "<plan/>"

    def test_the_answer_keeps_the_raw_rows_and_the_timing(self):
        result = make_backend()._parse_explain_result(PROFILE_ROWS, "SELECT * FROM t", 0.05)
        assert result.raw_rows == PROFILE_ROWS
        assert result.sql == "SELECT * FROM t"
        assert result.duration == 0.05

    def test_the_convenience_views_still_answer(self):
        result = make_backend()._parse_explain_result(PROFILE_ROWS, "SELECT * FROM t", 0.05)
        assert result.get_summary()["row_count"] == 2
        assert result.get_summary()["total_cost"] == 2.5
        assert result.get_warnings() == []
        assert result.get_operations() == [
            "SELECT * FROM t",
            "|--Clustered Index Scan(OBJECT:([t]))",
        ]
