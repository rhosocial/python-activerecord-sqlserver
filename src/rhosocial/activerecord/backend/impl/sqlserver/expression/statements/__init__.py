# src/rhosocial/activerecord/backend/impl/sqlserver/expression/statements/__init__.py
"""SQL Server DDL and statement expressions."""

import importlib

_MODULES = (
    'columnstore', 'constraint_state', 'create_table',
    'ddl.graph', 'ddl.routine', 'ddl.trigger', 'ddl.type',
    'extended_property', 'fulltext', 'rename', 'sequence', 'table_options',
)


def __getattr__(name):
    """Resolve a public name from this namespace lazily (no import cycles)."""
    for module_name in _MODULES:
        module = importlib.import_module(f'.{module_name}', __name__)
        members = vars(module)
        if name in members:
            return members[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
