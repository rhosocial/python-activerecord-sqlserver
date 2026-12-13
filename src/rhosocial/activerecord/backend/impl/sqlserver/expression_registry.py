# src/rhosocial/activerecord/backend/impl/sqlserver/expression_registry.py
"""SQL Server's expression table: core's kinds merged with SQL Server's own.

``SQLSERVER_EXPRESSIONS`` is the mapping this backend's expression package
declares. The published table is the merge of core's mapping and that one --
never a sibling backend's, and no dialect takes part.

Both mappings are data (``kind -> fully qualified class name``); resolution
imports a class only when an artifact names its kind.
"""

from rhosocial.activerecord.backend.expression_registry import (
    CORE_EXPRESSIONS,
    ExpressionRegistry,
    collect_expressions,
    merge_expressions,
)

#: The kinds SQL Server's own expression package declares.
SQLSERVER_EXPRESSIONS = collect_expressions(
    "rhosocial.activerecord.backend.impl.sqlserver.expression"
)

#: SQL Server's table: core's kinds plus SQL Server's own, frozen.
SQLSERVER_EXPRESSION_REGISTRY = ExpressionRegistry(
    merge_expressions(CORE_EXPRESSIONS, SQLSERVER_EXPRESSIONS)
).freeze()

__all__ = ["SQLSERVER_EXPRESSIONS", "SQLSERVER_EXPRESSION_REGISTRY"]
