# rhosocial/activerecord/backend/impl/sqlserver/expression/objects/__init__.py
"""Named schema objects SQL Server adds to the shared tree."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'Any': 'rhosocial.activerecord.backend.impl.sqlserver.expression.objects.index',
    'IndexDefinition': 'rhosocial.activerecord.backend.impl.sqlserver.expression.objects.index',
    'LocalTemporaryName': 'rhosocial.activerecord.backend.impl.sqlserver.expression.objects.objects',
    'Optional': 'rhosocial.activerecord.backend.impl.sqlserver.expression.objects.index',
    'PartitionFunction': 'rhosocial.activerecord.backend.impl.sqlserver.expression.objects.objects',
    'PartitionScheme': 'rhosocial.activerecord.backend.impl.sqlserver.expression.objects.objects',
    'SQLServerIndexDefinition': 'rhosocial.activerecord.backend.impl.sqlserver.expression.objects.index',
    'SQLServerPartitionFunction': 'rhosocial.activerecord.backend.impl.sqlserver.expression.objects.objects',
    'SQLServerPartitionScheme': 'rhosocial.activerecord.backend.impl.sqlserver.expression.objects.objects',
    'SQLServerTable': 'rhosocial.activerecord.backend.impl.sqlserver.expression.objects.objects',
    'SchemaObject': 'rhosocial.activerecord.backend.impl.sqlserver.expression.objects.objects',
    'Table': 'rhosocial.activerecord.backend.impl.sqlserver.expression.objects.objects',
}

__all__ = [
    'Any',
    'IndexDefinition',
    'LocalTemporaryName',
    'Optional',
    'PartitionFunction',
    'PartitionScheme',
    'SQLServerIndexDefinition',
    'SQLServerPartitionFunction',
    'SQLServerPartitionScheme',
    'SQLServerTable',
    'SchemaObject',
    'Table',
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
