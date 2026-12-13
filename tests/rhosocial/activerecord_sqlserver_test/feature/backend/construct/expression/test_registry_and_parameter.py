# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/expression/test_registry_and_parameter.py
"""Construction-level checks for SQL Server's Parameter rendering.

No connection is made: rendering happens entirely in the SQL Server dialect.
The expression table contract now lives in the shared rules backend contract.
"""

from rhosocial.activerecord.backend.expression import Parameter
from rhosocial.activerecord.backend.expression.column_types.column import Column
from rhosocial.activerecord.backend.expression.predicates import ComparisonPredicate
from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect


def _dialect() -> SQLServerDialect:
    return SQLServerDialect(version=(16, 0, 0))


def test_parameter_binds_by_default() -> None:
    sql, params = Parameter(_dialect(), 42).to_sql()
    assert sql == "?"
    assert params == (42,)


def test_inline_parameter_renders_backend_sql_text_with_no_params() -> None:
    sql, params = Parameter(_dialect(), "abc", inline=True).to_sql()
    assert sql == "'abc'"
    assert params == ()
    # SQL Server's literal mixin spells booleans 1/0 rather than TRUE/FALSE.
    assert Parameter(_dialect(), True, inline=True).to_sql() == ("1", ())
    assert Parameter(_dialect(), False, inline=True).to_sql() == ("0", ())


def test_raw_value_at_a_value_position_stays_out_of_sql() -> None:
    payload = "'; DROP TABLE users; --"
    predicate = ComparisonPredicate(_dialect(), "=", Column(_dialect(), "age"), payload)
    assert isinstance(predicate.right, Parameter)
    assert predicate.right.inline is False
    sql, params = predicate.to_sql()
    assert payload not in sql
    assert sql == "[age] = ?"
    assert params == (payload,)
