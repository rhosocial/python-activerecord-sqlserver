# rhosocial/activerecord/backend/impl/sqlserver/expression/operators/__init__.py
"""DDL/DML operator expressions: ALTER, constraints, MERGE, OUTPUT, PIVOT, partitions."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'AlterColumnAction': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.alter_column',
    'AlterTableAction': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.default_constraint',
    'Any': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.alter_column',
    'BaseExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.output',
    'ColumnAlterOperation': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.alter_column',
    'List': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.dml',
    'MergeStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.dml',
    'Optional': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.alter_column',
    'QueryStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.dml',
    'SQLServerAddDefaultConstraintAction': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.default_constraint',
    'SQLServerAlterColumn': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.alter_column',
    'SQLServerDropPartitionFunctionExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.partition',
    'SQLServerDropPartitionSchemeExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.partition',
    'SQLServerMergeExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.dml',
    'SQLServerOutputDeletedExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.output',
    'SQLServerOutputInsertedExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.output',
    'SQLServerPartitionByRangeClause': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.partition',
    'SQLServerPartitionFunctionExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.partition',
    'SQLServerPartitionFunctionMergeExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.partition',
    'SQLServerPartitionFunctionQueryStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.partition',
    'SQLServerPartitionFunctionSplitExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.partition',
    'SQLServerPartitionRangeDirection': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.partition',
    'SQLServerPartitionRangeQueryStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.partition',
    'SQLServerPartitionSchemeExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.partition',
    'SQLServerPartitionSchemeNextUsedExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.partition',
    'SQLServerPartitionSchemeQueryStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.partition',
    'SQLServerPartitionTableQueryStatement': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.partition',
    'SQLServerPivotExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.pivot',
    'SQLServerSelectIntoExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.dml',
    'SQLServerSwitchPartitionExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.partition',
    'SQLServerUnpivotExpression': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.pivot',
    'Sequence': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.pivot',
    'TYPE_CHECKING': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.alter_column',
    'Union': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.alter_column',
    'validate_partition_data_type': 'rhosocial.activerecord.backend.impl.sqlserver.expression.operators.partition',
}

__all__ = [
    'AlterColumnAction',
    'AlterTableAction',
    'Any',
    'BaseExpression',
    'ColumnAlterOperation',
    'List',
    'MergeStatement',
    'Optional',
    'QueryStatement',
    'SQLServerAddDefaultConstraintAction',
    'SQLServerAlterColumn',
    'SQLServerDropPartitionFunctionExpression',
    'SQLServerDropPartitionSchemeExpression',
    'SQLServerMergeExpression',
    'SQLServerOutputDeletedExpression',
    'SQLServerOutputInsertedExpression',
    'SQLServerPartitionByRangeClause',
    'SQLServerPartitionFunctionExpression',
    'SQLServerPartitionFunctionMergeExpression',
    'SQLServerPartitionFunctionQueryStatement',
    'SQLServerPartitionFunctionSplitExpression',
    'SQLServerPartitionRangeDirection',
    'SQLServerPartitionRangeQueryStatement',
    'SQLServerPartitionSchemeExpression',
    'SQLServerPartitionSchemeNextUsedExpression',
    'SQLServerPartitionSchemeQueryStatement',
    'SQLServerPartitionTableQueryStatement',
    'SQLServerPivotExpression',
    'SQLServerSelectIntoExpression',
    'SQLServerSwitchPartitionExpression',
    'SQLServerUnpivotExpression',
    'Sequence',
    'TYPE_CHECKING',
    'Union',
    'validate_partition_data_type',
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
