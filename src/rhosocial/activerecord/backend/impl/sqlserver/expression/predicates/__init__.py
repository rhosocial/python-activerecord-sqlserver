# rhosocial/activerecord/backend/impl/sqlserver/expression/predicates/__init__.py
"""SQL Server predicate expressions (graph MATCH, full-text contains/freetext)."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'SQLServerContainsPredicate': 'rhosocial.activerecord.backend.impl.sqlserver.expression.predicates.functions',
    'SQLServerFreetextPredicate': 'rhosocial.activerecord.backend.impl.sqlserver.expression.predicates.functions',
    'SQLServerMatchPredicate': 'rhosocial.activerecord.backend.impl.sqlserver.expression.predicates.graph',
}

__all__ = [
    'SQLServerContainsPredicate',
    'SQLServerFreetextPredicate',
    'SQLServerMatchPredicate',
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
