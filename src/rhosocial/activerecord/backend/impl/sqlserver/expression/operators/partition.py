# src/rhosocial/activerecord/backend/impl/sqlserver/expression/operators/partition.py
"""Partition DDL operations, re-exported from the canonical query-part module."""

from ..query_parts.partition import (
    SQLServerDropPartitionFunctionExpression,
    SQLServerDropPartitionSchemeExpression,
    SQLServerPartitionByRangeClause,
    SQLServerPartitionFunctionExpression,
    SQLServerPartitionFunctionMergeExpression,
    SQLServerPartitionFunctionQueryStatement,
    SQLServerPartitionFunctionSplitExpression,
    SQLServerPartitionRangeDirection,
    SQLServerPartitionRangeQueryStatement,
    SQLServerPartitionSchemeExpression,
    SQLServerPartitionSchemeNextUsedExpression,
    SQLServerPartitionSchemeQueryStatement,
    SQLServerPartitionTableQueryStatement,
    SQLServerSwitchPartitionExpression,
    validate_partition_data_type,
)

__all__ = [
    "SQLServerDropPartitionFunctionExpression",
    "SQLServerDropPartitionSchemeExpression",
    "SQLServerPartitionByRangeClause",
    "SQLServerPartitionFunctionExpression",
    "SQLServerPartitionFunctionMergeExpression",
    "SQLServerPartitionFunctionQueryStatement",
    "SQLServerPartitionFunctionSplitExpression",
    "SQLServerPartitionRangeDirection",
    "SQLServerPartitionRangeQueryStatement",
    "SQLServerPartitionSchemeExpression",
    "SQLServerPartitionSchemeNextUsedExpression",
    "SQLServerPartitionSchemeQueryStatement",
    "SQLServerPartitionTableQueryStatement",
    "SQLServerSwitchPartitionExpression",
    "validate_partition_data_type",
]
