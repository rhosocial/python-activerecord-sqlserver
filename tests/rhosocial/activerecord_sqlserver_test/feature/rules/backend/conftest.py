# tests/rhosocial/activerecord_sqlserver_test/feature/rules/backend/conftest.py
from __future__ import annotations

import importlib

import pytest

from rhosocial.activerecord.backend.expression_registry import ExpressionRegistry
from rhosocial.activerecord.backend.impl.sqlserver.expression_registry import (
    SQLSERVER_EXPRESSION_REGISTRY,
)
from rhosocial.activerecord.testsuite.feature.rules.backend.support import impl_root_of
from rhosocial.activerecord.testsuite.feature.rules.contracts.subject import (
    ExpressionSubject,
    Root,
)

IMPL = "rhosocial.activerecord.backend.impl.sqlserver"
PREFIX = "SQLServer"


@pytest.fixture
def subject() -> ExpressionSubject:
    """sqlserver's namespace, described without spelling its root."""
    expression = importlib.import_module(f"{IMPL}.expression")
    root = impl_root_of(expression)
    return ExpressionSubject(
        label="sqlserver",
        roots=(Root("sqlserver", root, IMPL),),
        prefix=PREFIX,
        open_package_root=root,
        impl_module_prefix=IMPL,
    )


@pytest.fixture
def registry() -> ExpressionRegistry:
    """SQL Server's published, frozen expression table."""
    return SQLSERVER_EXPRESSION_REGISTRY
