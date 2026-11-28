# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/expression/test_registry_and_parameter.py
"""Construction-level checks for SQL Server's expression table and Parameter.

No connection is made: the registry is a frozen value, and rendering happens
entirely in the SQL Server dialect.
"""

import importlib

import pytest

from rhosocial.activerecord.backend.expression import Parameter
from rhosocial.activerecord.backend.expression.core import Column
from rhosocial.activerecord.backend.expression.predicates import ComparisonPredicate
from rhosocial.activerecord.backend.expression_registry import (
    CORE_EXPRESSIONS,
    ExpressionRegistry,
)
from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect
from rhosocial.activerecord.backend.impl.sqlserver.expression_registry import (
    SQLSERVER_EXPRESSIONS,
    SQLSERVER_EXPRESSION_REGISTRY,
)


def _dialect() -> SQLServerDialect:
    return SQLServerDialect(version=(16, 0, 0))


def test_registry_is_a_frozen_expression_registry() -> None:
    assert isinstance(SQLSERVER_EXPRESSION_REGISTRY, ExpressionRegistry)
    assert SQLSERVER_EXPRESSION_REGISTRY.is_frozen is True


def test_kinds_are_exactly_core_union_sqlserver() -> None:
    expected = set(CORE_EXPRESSIONS) | set(SQLSERVER_EXPRESSIONS)
    actual = set(SQLSERVER_EXPRESSION_REGISTRY.node_kinds())
    assert actual == expected
    assert set(CORE_EXPRESSIONS) <= actual
    assert set(SQLSERVER_EXPRESSIONS) <= actual


def test_no_sibling_backend_only_kind_leaks_in() -> None:
    # SQLite is the sibling backend shipped with core; its private kinds must
    # not appear in SQL Server's table.
    sqlite = pytest.importorskip(
        "rhosocial.activerecord.backend.impl.sqlite.expression_registry"
    )
    sqlite_only = set(sqlite.SQLITE_EXPRESSIONS) - set(CORE_EXPRESSIONS)
    assert sqlite_only
    assert not (sqlite_only & set(SQLSERVER_EXPRESSION_REGISTRY.node_kinds()))


def test_parameter_kind_resolves_to_cores_parameter() -> None:
    assert SQLSERVER_EXPRESSION_REGISTRY.resolve_node("parameter") is Parameter


def test_a_sqlserver_owned_kind_resolves_to_its_class() -> None:
    kind = "sqlserver_bit_type"
    fqn = SQLSERVER_EXPRESSIONS[kind]
    module_name, _, qualname = fqn.rpartition(".")
    expected = getattr(importlib.import_module(module_name), qualname)
    assert SQLSERVER_EXPRESSION_REGISTRY.resolve_node(kind) is expected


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
