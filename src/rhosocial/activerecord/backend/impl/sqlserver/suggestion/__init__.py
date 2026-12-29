# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/__init__.py
"""SQL Server's concrete backend suggestions.

The suggestion data classes live in :mod:`rhosocial.activerecord.backend.suggestion`;
this package holds the backend's own answers to the suggestion protocols.

There is one module per partition-lifecycle point, mirroring the SQLite
suggestion package, plus one module for each of the four migration change-point
protocols (column reorder, table constraint change, table index change and
partition scheme change) and one for the table-reshape family (reshape, swap and
data copy). Shared plan-reading helpers and their common base live in
``_common.py``; the change-point projection readers live in
``_change_common.py``.
"""

from ._common import SQLServerPartitionSuggestionBase
from .column_reorder_suggestion import SQLServerColumnReorderSuggestionMixin
from .table_constraint_change_suggestion import SQLServerTableConstraintChangeSuggestionMixin
from .table_index_change_suggestion import SQLServerTableIndexChangeSuggestionMixin
from .partition_scheme_change_suggestion import SQLServerPartitionSchemeChangeSuggestionMixin
from .create_table_layout_suggestion import SQLServerCreateTableLayoutSuggestionMixin
from .data_type_suggestions import (
    SQLSERVER_DATA_TYPE_SUGGESTIONS,
    SQLServerDataTypeSuggestionsMixin,
)
from .column_type_suggestion import SQLServerColumnTypeSuggestionMixin
from .specific_column_type_suggestion import SQLServerSpecificColumnTypeSuggestionMixin
from .data_type_suggestion import SQLServerDataTypeSuggestionMixin
from .specific_data_type_suggestion import SQLServerSpecificDataTypeSuggestionMixin
from .data_adapter_suggestion import SQLServerDataAdapterSuggestionMixin
from .specific_data_adapter_suggestion import SQLServerSpecificDataAdapterSuggestionMixin
from .substitute_type_suggestion import SQLServerSubstituteTypeSuggestionMixin
from .function_suggestion import SQLServerFunctionSuggestionMixin
from .string_concatenation_suggestion import (
    SQLServerStringConcatenationSuggestionMixin,
)
from .generated_key_suggestion import SQLServerGeneratedKeySuggestionMixin
from .partition_add_suggestion import SQLServerPartitionAddSuggestionMixin
from .partition_build_suggestion import SQLServerPartitionBuildSuggestionMixin
from .partition_drop_suggestion import SQLServerPartitionDropSuggestionMixin
from .partition_exchange_suggestion import SQLServerPartitionExchangeSuggestionMixin
from .partition_merge_suggestion import SQLServerPartitionMergeSuggestionMixin
from .partition_retention_suggestion import SQLServerPartitionRetentionSuggestionMixin
from .partition_split_suggestion import SQLServerPartitionSplitSuggestionMixin
from .create_table_suggestion import SQLServerCreateTableSuggestionMixin
from .drop_table_suggestion import SQLServerDropTableSuggestionMixin
from .alter_column_suggestion import SQLServerAlterColumnSuggestionMixin
from .alter_index_suggestion import SQLServerAlterIndexSuggestionMixin
from .alter_constraint_suggestion import SQLServerAlterConstraintSuggestionMixin
from .alter_comment_suggestion import SQLServerAlterCommentSuggestionMixin
from .alter_sequence_suggestion import SQLServerAlterSequenceSuggestionMixin
from .alter_table_level_suggestion import SQLServerAlterTableLevelSuggestionMixin
from .table_reshape_suggestion import SQLServerTableReshapeSuggestionMixin
from .partition_remove_partitioning_suggestion import (
    SQLServerPartitionRemovePartitioningSuggestionMixin,
)
from .partition_table_drop_suggestion import SQLServerPartitionTableDropSuggestionMixin
from .dml_returning_suggestion import SQLServerDMLReturningSuggestionMixin
from .batch_limits_suggestion import SQLServerBatchLimitsSuggestionMixin
from .index_type_suggestion import SQLServerIndexTypeSuggestionMixin
from .upsert_suggestion import SQLServerUpsertSuggestionMixin

__all__ = [
    "SQLServerPartitionSuggestionBase",
    "SQLServerColumnReorderSuggestionMixin",
    "SQLServerTableConstraintChangeSuggestionMixin",
    "SQLServerTableIndexChangeSuggestionMixin",
    "SQLServerPartitionSchemeChangeSuggestionMixin",
    "SQLServerCreateTableLayoutSuggestionMixin",
    "SQLServerGeneratedKeySuggestionMixin",
    "SQLSERVER_DATA_TYPE_SUGGESTIONS",
    "SQLServerDataTypeSuggestionsMixin",
    "SQLServerColumnTypeSuggestionMixin",
    "SQLServerSpecificColumnTypeSuggestionMixin",
    "SQLServerDataTypeSuggestionMixin",
    "SQLServerSpecificDataTypeSuggestionMixin",
    "SQLServerDataAdapterSuggestionMixin",
    "SQLServerSpecificDataAdapterSuggestionMixin",
    "SQLServerSubstituteTypeSuggestionMixin",
    "SQLServerFunctionSuggestionMixin",
    "SQLServerStringConcatenationSuggestionMixin",
    "SQLServerPartitionAddSuggestionMixin",
    "SQLServerPartitionBuildSuggestionMixin",
    "SQLServerPartitionDropSuggestionMixin",
    "SQLServerPartitionExchangeSuggestionMixin",
    "SQLServerPartitionMergeSuggestionMixin",
    "SQLServerPartitionRetentionSuggestionMixin",
    "SQLServerPartitionSplitSuggestionMixin",
    "SQLServerCreateTableSuggestionMixin",
    "SQLServerDropTableSuggestionMixin",
    "SQLServerAlterColumnSuggestionMixin",
    "SQLServerAlterIndexSuggestionMixin",
    "SQLServerAlterConstraintSuggestionMixin",
    "SQLServerAlterCommentSuggestionMixin",
    "SQLServerAlterSequenceSuggestionMixin",
    "SQLServerAlterTableLevelSuggestionMixin",
    "SQLServerTableReshapeSuggestionMixin",
    "SQLServerPartitionRemovePartitioningSuggestionMixin",
    "SQLServerPartitionTableDropSuggestionMixin",
    "SQLServerDMLReturningSuggestionMixin",
    "SQLServerBatchLimitsSuggestionMixin",
    "SQLServerIndexTypeSuggestionMixin",
    "SQLServerUpsertSuggestionMixin",
]
