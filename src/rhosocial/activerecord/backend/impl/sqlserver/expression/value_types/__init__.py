# rhosocial/activerecord/backend/impl/sqlserver/expression/value_types/__init__.py
"""SQL Server value types: SET literals and JSON value expressions."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'AliasableMixin': 'rhosocial.activerecord.backend.impl.sqlserver.expression.value_types.set_type',
    'ComparisonMixin': 'rhosocial.activerecord.backend.impl.sqlserver.expression.value_types.set_type',
    'List': 'rhosocial.activerecord.backend.impl.sqlserver.expression.value_types.set_type',
    'Optional': 'rhosocial.activerecord.backend.impl.sqlserver.expression.value_types.set_type',
    'SQLServerFindInSetExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.value_types.set_type',
    'SQLServerJSONArrayExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.value_types.json',
    'SQLServerJSONContainsExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.value_types.json',
    'SQLServerJSONExtractExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.value_types.json',
    'SQLServerJSONObjectExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.value_types.json',
    'SQLServerJSONRemoveExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.value_types.json',
    'SQLServerJSONSetExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.value_types.json',
    'SQLServerJSONTypeExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.value_types.json',
    'SQLServerJSONUnquoteExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.value_types.json',
    'SQLServerJSONValidExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.value_types.json',
    'SQLServerSetContainsExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.value_types.set_type',
    'SQLServerSetLiteralExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.value_types.set_type',
    'SQLValue': 'rhosocial.activerecord.backend.impl.sqlserver.expression.value_types.set_type',
    'TYPE_CHECKING': 'rhosocial.activerecord.backend.impl.sqlserver.expression.value_types.set_type',
}

__all__ = [
    'AliasableMixin',
    'ComparisonMixin',
    'List',
    'Optional',
    'SQLServerFindInSetExpression',
    'SQLServerJSONArrayExpression',
    'SQLServerJSONContainsExpression',
    'SQLServerJSONExtractExpression',
    'SQLServerJSONObjectExpression',
    'SQLServerJSONRemoveExpression',
    'SQLServerJSONSetExpression',
    'SQLServerJSONTypeExpression',
    'SQLServerJSONUnquoteExpression',
    'SQLServerJSONValidExpression',
    'SQLServerSetContainsExpression',
    'SQLServerSetLiteralExpression',
    'SQLValue',
    'TYPE_CHECKING',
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
