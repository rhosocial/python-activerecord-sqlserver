# rhosocial/activerecord/backend/impl/sqlserver/expression/introspection/__init__.py
"""SQL Server catalog introspection query statements."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'IntrospectionExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.introspection.introspection',
    'Optional': 'rhosocial.activerecord.backend.impl.sqlserver.expression.introspection.introspection',
    'SQLServerConstraintListQueryStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.introspection.introspection',
    'SQLServerExtendedPropertyListQueryStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.introspection.introspection',
    'SQLServerPrimaryKeyQueryStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.introspection.introspection',
    'SQLServerRoutineListQueryStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.introspection.introspection',
    'SQLServerSchemaListQueryStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.introspection.introspection',
    'SQLServerSequenceListQueryStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.introspection.introspection',
    'SQLServerTemporalHistoryListQueryStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.introspection.introspection',
    'SQLServerTypeListQueryStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.introspection.introspection',
    'TYPE_CHECKING': 'rhosocial.activerecord.backend.impl.sqlserver.expression.introspection.introspection',
    'Tuple': 'rhosocial.activerecord.backend.impl.sqlserver.expression.introspection.introspection',
}

__all__ = [
    'IntrospectionExpression',
    'Optional',
    'SQLServerConstraintListQueryStatement',
    'SQLServerExtendedPropertyListQueryStatement',
    'SQLServerPrimaryKeyQueryStatement',
    'SQLServerRoutineListQueryStatement',
    'SQLServerSchemaListQueryStatement',
    'SQLServerSequenceListQueryStatement',
    'SQLServerTemporalHistoryListQueryStatement',
    'SQLServerTypeListQueryStatement',
    'TYPE_CHECKING',
    'Tuple',
]


def __getattr__(name):
    """Resolve a public name from this namespace lazily (no import cycles)."""
    module_name = _EXPORTS.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module = importlib.import_module(module_name)
    value = vars(module)[name]
    globals()[name] = value
    return value
