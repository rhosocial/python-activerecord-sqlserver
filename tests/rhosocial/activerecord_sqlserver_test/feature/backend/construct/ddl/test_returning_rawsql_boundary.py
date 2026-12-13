# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/ddl/test_returning_rawsql_boundary.py
"""Regression tests for the deliberate RawSQL boundary in SQL Server OUTPUT.

The only tolerated RawSQL references are the KEEP branch in the returning mixin
and this file, which verifies a caller-supplied node is still accepted.
"""

import pytest
from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression import AllColumnsWildcard, ReturningClause
from rhosocial.activerecord.backend.expression.operators import RawSQL

from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect


def test_output_accepts_caller_supplied_node():
    """KEEP 边界回归：调用方自建节点能被接受，且库内不加 isinstance 拒绝。"""
    d = SQLServerDialect()
    clause = ReturningClause(d, expressions=[RawSQL(d, "SOME_COLUMN")])
    sql, params = d.render_returning_clause(clause, "INSERTED")
    assert sql == "OUTPUT INSERTED.SOME_COLUMN"
    assert params == ()


def test_output_still_rejects_wildcards():
    d = SQLServerDialect()
    clause = ReturningClause(d, expressions=[AllColumnsWildcard(d)])
    with pytest.raises(UnsupportedFeatureError, match="explicit column"):
        d.render_returning_clause(clause, "INSERTED")
