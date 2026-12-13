# rhosocial/activerecord/backend/impl/sqlserver/expression/functions/__init__.py
"""Standalone functions, JSON, OPENJSON and spatial expressions for SQL Server."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'AliasableMixin': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.json',
    'Any': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.functions',
    'BaseExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.functions',
    'ComparisonMixin': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.json',
    'Dict': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.json',
    'List': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.json',
    'OpenJsonColumn': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.openjson',
    'Optional': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.functions',
    'SQLServerContainsPredicate': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.functions',
    'SQLServerCreateSpatialIndexStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.spatial',
    'SQLServerFreetextPredicate': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.functions',
    'SQLServerJSONArrayExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.json',
    'SQLServerJSONContainsExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.json',
    'SQLServerJSONExtractExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.json',
    'SQLServerJSONObjectExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.json',
    'SQLServerJSONRemoveExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.json',
    'SQLServerJSONSetExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.json',
    'SQLServerJSONTypeExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.json',
    'SQLServerJSONUnquoteExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.json',
    'SQLServerJSONValidExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.json',
    'SQLServerOpenJsonExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.openjson',
    'SQLServerSTAsGeoJSONExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.spatial',
    'SQLServerSTAsTextExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.spatial',
    'SQLServerSTContainsExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.spatial',
    'SQLServerSTDistanceExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.spatial',
    'SQLServerSTDistanceSphereExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.spatial',
    'SQLServerSTGeomFromTextExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.spatial',
    'SQLServerSTIntersectsExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.spatial',
    'SQLServerSTWithinExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.spatial',
    'SQLServerSpatialLiteralExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.spatial',
    'SQLServerTryCastExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.functions',
    'SQLServerTryConvertExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.functions',
    'SQLValue': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.json',
    'TYPE_CHECKING': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.functions',
    'Tuple': 'rhosocial.activerecord.backend.impl.sqlserver.expression.functions.json',
}

__all__ = [
    'AliasableMixin',
    'Any',
    'BaseExpression',
    'ComparisonMixin',
    'Dict',
    'List',
    'OpenJsonColumn',
    'Optional',
    'SQLServerContainsPredicate',
    'SQLServerCreateSpatialIndexStatement',
    'SQLServerFreetextPredicate',
    'SQLServerJSONArrayExpression',
    'SQLServerJSONContainsExpression',
    'SQLServerJSONExtractExpression',
    'SQLServerJSONObjectExpression',
    'SQLServerJSONRemoveExpression',
    'SQLServerJSONSetExpression',
    'SQLServerJSONTypeExpression',
    'SQLServerJSONUnquoteExpression',
    'SQLServerJSONValidExpression',
    'SQLServerOpenJsonExpression',
    'SQLServerSTAsGeoJSONExpression',
    'SQLServerSTAsTextExpression',
    'SQLServerSTContainsExpression',
    'SQLServerSTDistanceExpression',
    'SQLServerSTDistanceSphereExpression',
    'SQLServerSTGeomFromTextExpression',
    'SQLServerSTIntersectsExpression',
    'SQLServerSTWithinExpression',
    'SQLServerSpatialLiteralExpression',
    'SQLServerTryCastExpression',
    'SQLServerTryConvertExpression',
    'SQLValue',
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
