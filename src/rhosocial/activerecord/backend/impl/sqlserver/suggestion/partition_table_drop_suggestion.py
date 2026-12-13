# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/partition_table_drop_suggestion.py
"""SQL Server's whole-partitioned-table drop suggestion."""

from __future__ import annotations

from ....suggestion import (
    DropTableRequest,
    PartitionOperation,
    PartitionTableDropRequest,
    PartitionTableDropSuggestion,
    SuggestionAnswerStatus,
)

__all__ = ["SQLServerPartitionTableDropSuggestionMixin"]


class SQLServerPartitionTableDropSuggestionMixin:
    """Adapt this backend's DROP TABLE answer to the partition operation value."""

    def suggest_partition_table_drop(
        self, request: PartitionTableDropRequest
    ) -> PartitionTableDropSuggestion:
        answer = self.suggest_drop_table(DropTableRequest(table=request.table))
        refused = answer.status is SuggestionAnswerStatus.REFUSED
        return PartitionTableDropSuggestion(
            status=answer.status,
            state=answer.state,
            operations=answer.statements,
            alternatives=(PartitionOperation.TABLE_DROP,) if refused else (),
            property_reports=answer.property_reports,
        )
