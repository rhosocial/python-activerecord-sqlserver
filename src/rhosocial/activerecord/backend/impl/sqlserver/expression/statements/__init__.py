# rhosocial/activerecord/backend/impl/sqlserver/expression/statements/__init__.py
"""SQL Server DDL and statement expressions."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'Any': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.create_table',
    'BaseExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.columnstore',
    'ColumnDefinition': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.create_table',
    'CreateTableOptions': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.create_table',
    'CreateTableStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.create_table',
    'EXTENDED_PROPERTY_OPERATIONS': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.extended_property',
    'IndexDefinition': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.create_table',
    'List': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.create_table',
    'Optional': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.constraint_state',
    'RENAME_OBJECT_KINDS': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.rename',
    'ALTER_INDEX_ACTIONS': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.alter_index',
    'SQLServerAliasTypeDefinition': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.ddl.type',
    'SQLServerAlterIndexStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.alter_index',
    'SQLServerCheckConstraintStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.constraint_state',
    'SQLServerClrTypeDefinition': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.ddl.type',
    'SQLServerColumnstoreIndexStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.columnstore',
    'SQLServerCreateFullTextCatalogStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.fulltext',
    'SQLServerCreateFullTextIndexStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.fulltext',
    'SQLServerCreateFunctionStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.ddl.routine',
    'SQLServerCreateProcedureStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.ddl.routine',
    'SQLServerCreateTableOptions': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.table_options',
    'SQLServerCreateTableStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.create_table',
    'SQLServerCreateTriggerStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.ddl.trigger',
    'SQLServerDropFullTextCatalogStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.fulltext',
    'SQLServerDropFullTextIndexStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.fulltext',
    'SQLServerDropRoutineStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.ddl.routine',
    'SQLServerDropTriggerStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.ddl.trigger',
    'SQLServerDropTypeExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.ddl.type',
    'SQLServerExtendedPropertyWriteStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.extended_property',
    'SQLServerNextValueForExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.sequence',
    'SQLServerNocheckConstraintStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.constraint_state',
    'SQLServerRenameObjectStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.rename',
    'SQLServerRenameTypeStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.ddl.type',
    'SQLServerTableTypeDefinition': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.ddl.type',
    'SQLServerTypeNullability': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.ddl.type',
    'Sequence': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.columnstore',
    'StorageOptionsExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.create_table',
    'TYPE_CHECKING': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.columnstore',
    'TableConstraint': 'rhosocial.activerecord.backend.impl.sqlserver.expression.statements.create_table',
}

__all__ = [
    'ALTER_INDEX_ACTIONS',
    'Any',
    'BaseExpression',
    'ColumnDefinition',
    'CreateTableOptions',
    'CreateTableStatement',
    'EXTENDED_PROPERTY_OPERATIONS',
    'IndexDefinition',
    'List',
    'Optional',
    'RENAME_OBJECT_KINDS',
    'SQLServerAlterIndexStatement',
    'SQLServerCheckConstraintStatement',
    'SQLServerColumnstoreIndexStatement',
    'SQLServerCreateFullTextCatalogStatement',
    'SQLServerCreateFullTextIndexStatement',
    'SQLServerCreateTableOptions',
    'SQLServerCreateTableStatement',
    'SQLServerDropFullTextCatalogStatement',
    'SQLServerDropFullTextIndexStatement',
    'SQLServerExtendedPropertyWriteStatement',
    'SQLServerNextValueForExpression',
    'SQLServerNocheckConstraintStatement',
    'SQLServerRenameObjectStatement',
    'Sequence',
    'StorageOptionsExpression',
    'TYPE_CHECKING',
    'TableConstraint',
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
