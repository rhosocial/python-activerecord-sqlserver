# rhosocial/activerecord/backend/impl/sqlserver/expression/sources/__init__.py
"""Row sources: graph node/edge references and OPENJSON table-valued sources."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'Any': 'rhosocial.activerecord.backend.impl.sqlserver.expression.sources.graph',
    'BaseExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.sources.graph',
    'Column': 'rhosocial.activerecord.backend.impl.sqlserver.expression.sources.graph',
    'Enum': 'rhosocial.activerecord.backend.impl.sqlserver.expression.sources.graph',
    'List': 'rhosocial.activerecord.backend.impl.sqlserver.expression.sources.graph',
    'OpenJsonColumn': 'rhosocial.activerecord.backend.impl.sqlserver.expression.sources.openjson',
    'Optional': 'rhosocial.activerecord.backend.impl.sqlserver.expression.sources.graph',
    'SQLPredicate': 'rhosocial.activerecord.backend.impl.sqlserver.expression.sources.graph',
    'SQLServerForPathTable': 'rhosocial.activerecord.backend.impl.sqlserver.expression.sources.graph',
    'SQLServerGraphDirection': 'rhosocial.activerecord.backend.impl.sqlserver.expression.sources.graph',
    'SQLServerGraphEdgeRef': 'rhosocial.activerecord.backend.impl.sqlserver.expression.sources.graph',
    'SQLServerGraphNodeRef': 'rhosocial.activerecord.backend.impl.sqlserver.expression.sources.graph',
    'SQLServerGraphPathAggregate': 'rhosocial.activerecord.backend.impl.sqlserver.expression.sources.graph',
    'SQLServerGraphPattern': 'rhosocial.activerecord.backend.impl.sqlserver.expression.sources.graph',
    'SQLServerGraphPseudoColumn': 'rhosocial.activerecord.backend.impl.sqlserver.expression.sources.graph',
    'SQLServerMatchPredicate': 'rhosocial.activerecord.backend.impl.sqlserver.expression.sources.graph',
    'SQLServerOpenJsonExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.sources.openjson',
    'SQLServerShortestPathExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.sources.graph',
    'Sequence': 'rhosocial.activerecord.backend.impl.sqlserver.expression.sources.graph',
    'TYPE_CHECKING': 'rhosocial.activerecord.backend.impl.sqlserver.expression.sources.graph',
    'Tuple': 'rhosocial.activerecord.backend.impl.sqlserver.expression.sources.graph',
    '_as_direction': 'rhosocial.activerecord.backend.impl.sqlserver.expression.sources.graph',
    'dataclass': 'rhosocial.activerecord.backend.impl.sqlserver.expression.sources.openjson',
}

__all__ = [
    'Any',
    'BaseExpression',
    'Column',
    'Enum',
    'List',
    'OpenJsonColumn',
    'Optional',
    'SQLPredicate',
    'SQLServerForPathTable',
    'SQLServerGraphDirection',
    'SQLServerGraphEdgeRef',
    'SQLServerGraphNodeRef',
    'SQLServerGraphPathAggregate',
    'SQLServerGraphPattern',
    'SQLServerGraphPseudoColumn',
    'SQLServerMatchPredicate',
    'SQLServerOpenJsonExpression',
    'SQLServerShortestPathExpression',
    'Sequence',
    'TYPE_CHECKING',
    'Tuple',
    'dataclass',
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
