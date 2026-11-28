# rhosocial/activerecord/backend/impl/sqlserver/expression/types/__init__.py
"""SQL Server data type expressions."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'BlobType': 'rhosocial.activerecord.backend.impl.sqlserver.expression.types.types',
    'BooleanType': 'rhosocial.activerecord.backend.impl.sqlserver.expression.types.types',
    'CharType': 'rhosocial.activerecord.backend.impl.sqlserver.expression.types.types',
    'LENGTH_PARAMETERS': 'rhosocial.activerecord.backend.impl.sqlserver.expression.types.types',
    'Optional': 'rhosocial.activerecord.backend.impl.sqlserver.expression.types.types',
    'SQLServerBitType': 'rhosocial.activerecord.backend.impl.sqlserver.expression.types.types',
    'SQLServerImageType': 'rhosocial.activerecord.backend.impl.sqlserver.expression.types.types',
    'SQLServerNCharType': 'rhosocial.activerecord.backend.impl.sqlserver.expression.types.types',
    'SQLServerNVarCharMaxType': 'rhosocial.activerecord.backend.impl.sqlserver.expression.types.types',
    'SQLServerNVarCharType': 'rhosocial.activerecord.backend.impl.sqlserver.expression.types.types',
    'SQLServerTinyIntType': 'rhosocial.activerecord.backend.impl.sqlserver.expression.types.types',
    'SQLServerUniqueIdentifierType': 'rhosocial.activerecord.backend.impl.sqlserver.expression.types.types',
    'SQLServerVarBinaryMaxType': 'rhosocial.activerecord.backend.impl.sqlserver.expression.types.types',
    'SQLServerVarBinaryType': 'rhosocial.activerecord.backend.impl.sqlserver.expression.types.types',
    'SQLServerXmlType': 'rhosocial.activerecord.backend.impl.sqlserver.expression.types.types',
    'TinyIntType': 'rhosocial.activerecord.backend.impl.sqlserver.expression.types.types',
    'UUIDType': 'rhosocial.activerecord.backend.impl.sqlserver.expression.types.types',
    'VarBinaryType': 'rhosocial.activerecord.backend.impl.sqlserver.expression.types.types',
    'VarCharType': 'rhosocial.activerecord.backend.impl.sqlserver.expression.types.types',
    'XmlType': 'rhosocial.activerecord.backend.impl.sqlserver.expression.types.types',
}

__all__ = [
    'BlobType',
    'BooleanType',
    'CharType',
    'LENGTH_PARAMETERS',
    'Optional',
    'SQLServerBitType',
    'SQLServerImageType',
    'SQLServerNCharType',
    'SQLServerNVarCharMaxType',
    'SQLServerNVarCharType',
    'SQLServerTinyIntType',
    'SQLServerUniqueIdentifierType',
    'SQLServerVarBinaryMaxType',
    'SQLServerVarBinaryType',
    'SQLServerXmlType',
    'TinyIntType',
    'UUIDType',
    'VarBinaryType',
    'VarCharType',
    'XmlType',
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
