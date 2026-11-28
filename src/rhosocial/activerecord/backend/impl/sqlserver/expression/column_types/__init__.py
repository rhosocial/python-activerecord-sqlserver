# src/rhosocial/activerecord/backend/impl/sqlserver/expression/column_types/__init__.py
"""SQL Server column definition and options types."""

import importlib

_MODULES = ('column',)


def __getattr__(name):
    """Resolve a public name from this namespace lazily (no import cycles)."""
    for module_name in _MODULES:
        module = importlib.import_module(f'.{module_name}', __name__)
        members = vars(module)
        if name in members:
            return members[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
