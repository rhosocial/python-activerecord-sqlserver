# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/partition_remove_partitioning_suggestion.py
"""SQL Server's partition remove-partitioning suggestion."""

from __future__ import annotations

from ....suggestion import (
    PartitionOperation,
    PartitionProperty,
    PartitionRemovePartitioningRequest,
    PartitionRemovePartitioningSuggestion,
)

from ._common import SQLServerPartitionSuggestionBase, _refused

__all__ = ["SQLServerPartitionRemovePartitioningSuggestionMixin"]


class SQLServerPartitionRemovePartitioningSuggestionMixin(SQLServerPartitionSuggestionBase):
    """Refuse in-place scheme removal; the scaffolding must be rebuilt."""

    def suggest_partition_remove_partitioning(
        self, request: PartitionRemovePartitioningRequest
    ) -> PartitionRemovePartitioningSuggestion:
        return _refused(
            request,
            PartitionRemovePartitioningSuggestion,
            alternatives=(PartitionOperation.REBUILD,),
            reasons={
                PartitionProperty.TABLE: (
                    "SQL Server has no in-place ALTER of a partitioned table's scheme; "
                    "drop and recreate the partition function and scheme"
                ),
                PartitionProperty.STRATEGY: (
                    "changing the function's type or direction needs the scaffolding recreated"
                ),
            },
        )
