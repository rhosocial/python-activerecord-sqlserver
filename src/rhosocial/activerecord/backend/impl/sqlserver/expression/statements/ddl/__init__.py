# src/rhosocial/activerecord/backend/impl/sqlserver/expression/statements/ddl/__init__.py
"""SQL Server procedure, trigger, graph and user-defined type DDL statements."""

import importlib

_MODULES = ('graph', 'routine', 'trigger', 'type')


def __getattr__(name):
    """Resolve a public name from this namespace lazily (no import cycles)."""
    for module_name in _MODULES:
        module = importlib.import_module(f'.{module_name}', __name__)
        members = vars(module)
        if name in members:
            return members[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
