# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/expression/test_having_without_group_by.py
"""SQL Server allows HAVING without GROUP BY (one implicit aggregated group)."""

from rhosocial.activerecord.backend.expression import (
    Column,
    ComparisonPredicate,
    GroupByHavingClause,
    Parameter,
    count,
)
from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect


def test_sqlserver_supports_and_formats_having_without_group_by():
    dialect = SQLServerDialect()

    assert dialect.supports_having_without_group_by() is True

    having = ComparisonPredicate(dialect, ">", count(dialect, Column(dialect, "id")), Parameter(dialect, 1))
    sql, params = GroupByHavingClause(dialect, group_by=[], having=having).to_sql()

    assert "GROUP BY" not in sql
    assert sql.startswith("HAVING COUNT(")
    assert params == (1,)
