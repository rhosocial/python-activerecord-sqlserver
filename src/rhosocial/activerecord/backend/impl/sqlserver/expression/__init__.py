# src/rhosocial/activerecord/backend/impl/sqlserver/expression/__init__.py
"""SQL Server-specific expression classes.

One naming rule holds for every class in this package: its **kind** spells the
backend's name as a single word. ``SQLServer`` is a compound name -- the
generic consecutive-capital rule reads it as ``SQL`` + ``Server`` -- so each
node here carries ``KIND_RESERVED = ("SQLServer",)``, which is *data* rather
than behaviour: no class overrides ``kind()``, and the whole backend spells the
same way, exactly as SQLite keeps ``SQLite`` whole (``sqlite_integer_type``) and
MySQL keeps ``MySQL`` (``mysql_big_int_type``). The parallel form here is
therefore ``SQLServerBitType`` -> ``sqlserver_bit_type``, with the ``_type``
suffix kept on both sides of the core/backend seam. The audit that settles the
set is ``scripts/expression_lineage.py``, read off the running code.
"""

from .column_types import SQLServerColumnDefinition, SQLServerColumnOptions
from .functions import (
    SQLServerContainsPredicate,
    SQLServerFreetextPredicate,
    SQLServerTryCastExpression,
    SQLServerTryConvertExpression,
)
from .objects import (
    PartitionFunction,
    PartitionScheme,
    SQLServerIndexDefinition,
    SQLServerPartitionFunction,
    SQLServerPartitionScheme,
    SQLServerTable,
)
from .operators import (
    SQLServerAddDefaultConstraintAction,
    SQLServerAlterColumn,
    SQLServerMergeExpression,
    SQLServerOutputDeletedExpression,
    SQLServerOutputInsertedExpression,
    SQLServerPivotExpression,
    SQLServerSelectIntoExpression,
    SQLServerUnpivotExpression,
)
from .query_parts import (
    SQLServerOptionHintClause,
    SQLServerReadPastHint,
    SQLServerSystemVersioningClause,
    SQLServerTableHint,
    SQLServerTableHintClause,
    SQLServerTemporalPeriodDefinition,
    hash_join_hint,
    loop_join_hint,
    maxdop_hint,
    merge_join_hint,
    optimize_for_hint,
    recompile_hint,
)
from .sources import (
    OpenJsonColumn,
    SQLServerForPathTable,
    SQLServerGraphDirection,
    SQLServerGraphEdgeRef,
    SQLServerGraphNodeRef,
    SQLServerGraphPathAggregate,
    SQLServerGraphPattern,
    SQLServerGraphPseudoColumn,
    SQLServerMatchPredicate,
    SQLServerOpenJsonExpression,
    SQLServerShortestPathExpression,
)
from .statements import (
    ALTER_INDEX_ACTIONS,
    SQLServerAliasTypeDefinition,
    SQLServerAlterIndexStatement,
    SQLServerCheckConstraintStatement,
    SQLServerClrTypeDefinition,
    SQLServerColumnstoreIndexStatement,
    SQLServerCreateFullTextCatalogStatement,
    SQLServerCreateFullTextIndexStatement,
    SQLServerCreateFunctionStatement,
    SQLServerCreateProcedureStatement,
    SQLServerCreateTableOptions,
    SQLServerCreateTableStatement,
    SQLServerCreateTriggerStatement,
    SQLServerDropFullTextCatalogStatement,
    SQLServerDropFullTextIndexStatement,
    SQLServerDropRoutineStatement,
    SQLServerDropTriggerStatement,
    SQLServerDropTypeExpression,
    SQLServerExtendedPropertyWriteStatement,
    SQLServerNextValueForExpression,
    SQLServerNocheckConstraintStatement,
    SQLServerRenameObjectStatement,
    SQLServerRenameTypeStatement,
    SQLServerTableTypeDefinition,
    SQLServerTypeNullability,
)

__all__ = [
    "SQLServerTable",
    "SQLServerPartitionFunction",
    "SQLServerPartitionScheme",
    "PartitionFunction",
    "PartitionScheme",
    "SQLServerOutputInsertedExpression",
    "SQLServerOutputDeletedExpression",
    "SQLServerTableHintClause",
    "SQLServerTableHint",
    "SQLServerReadPastHint",
    "SQLServerTemporalPeriodDefinition",
    "SQLServerSystemVersioningClause",
    "SQLServerOpenJsonExpression",
    "OpenJsonColumn",
    "SQLServerNextValueForExpression",
    "SQLServerMergeExpression",
    "SQLServerSelectIntoExpression",
    "SQLServerOptionHintClause",
    "recompile_hint",
    "maxdop_hint",
    "optimize_for_hint",
    "hash_join_hint",
    "loop_join_hint",
    "merge_join_hint",
    "SQLServerPivotExpression",
    "SQLServerGraphDirection",
    "SQLServerGraphPseudoColumn",
    "SQLServerGraphNodeRef",
    "SQLServerGraphEdgeRef",
    "SQLServerGraphPattern",
    "SQLServerMatchPredicate",
    "SQLServerShortestPathExpression",
    "SQLServerGraphPathAggregate",
    "SQLServerForPathTable",
    "SQLServerUnpivotExpression",
    "SQLServerCreateTableOptions",
    "SQLServerColumnDefinition",
    "SQLServerColumnOptions",
    "SQLServerAlterColumn",
    "SQLServerIndexDefinition",
    "SQLServerCreateTableStatement",
    "ALTER_INDEX_ACTIONS",
    "SQLServerAlterIndexStatement",
    "SQLServerColumnstoreIndexStatement",
    "SQLServerCheckConstraintStatement",
    "SQLServerNocheckConstraintStatement",
    "SQLServerExtendedPropertyWriteStatement",
    "SQLServerRenameObjectStatement",
    "SQLServerAddDefaultConstraintAction",
    "SQLServerCreateFullTextCatalogStatement",
    "SQLServerDropFullTextCatalogStatement",
    "SQLServerCreateFullTextIndexStatement",
    "SQLServerDropFullTextIndexStatement",
    "SQLServerCreateProcedureStatement",
    "SQLServerCreateFunctionStatement",
    "SQLServerDropRoutineStatement",
    "SQLServerCreateTriggerStatement",
    "SQLServerDropTriggerStatement",
    "SQLServerTypeNullability",
    "SQLServerAliasTypeDefinition",
    "SQLServerTableTypeDefinition",
    "SQLServerClrTypeDefinition",
    "SQLServerDropTypeExpression",
    "SQLServerRenameTypeStatement",
    "SQLServerTryCastExpression",
    "SQLServerTryConvertExpression",
    "SQLServerContainsPredicate",
    "SQLServerFreetextPredicate",
]

from . import ddl  # migration-facing DDL surface

