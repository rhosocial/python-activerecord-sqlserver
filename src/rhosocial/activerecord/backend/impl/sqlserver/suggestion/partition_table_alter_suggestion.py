# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/partition_table_alter_suggestion.py
"""SQL Server's partition table-alter suggestion.

SQL Server has no in-place ALTER of a partitioned table's scheme, so there is
no honest expression chain to return: the answer is the explicit "unsupported"
state (``False``) for every strategy.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionFallback,
    PartitionProperty,
    PartitionRequest,
    PartitionTableAlterSuggestion,
)
from ....suggestion.definitions import partition_property_reports
from ._common import SQLServerPartitionSuggestionBase

__all__ = ["SQLServerPartitionTableAlterSuggestionMixin"]


class SQLServerPartitionTableAlterSuggestionMixin(SQLServerPartitionSuggestionBase):
    """Answer SQL Server's lack of an in-place partitioned-table ALTER."""

    def suggest_partition_table_alter(
        self, request: PartitionRequest
    ) -> PartitionTableAlterSuggestion:
        """SQL Server has no in-place ALTER of a partitioned table's scheme.

        Changing a function's type or direction means dropping and recreating
        the scaffolding, which moves every row; the maintenance executor
        refused that and asked the caller to do it explicitly. There is no
        honest expression chain here, so the answer is ``False``; the fallback
        names rebuilding, and the reason spells out what that rebuild is.
        """
        reports = partition_property_reports(
            request.requested,
            (),
            {
                PartitionProperty.TABLE: (
                    "SQL Server has no in-place ALTER of a partitioned table's scheme"
                ),
                PartitionProperty.STRATEGY: "changing the function's type or direction needs "
                "the scaffolding recreated",
            },
        )
        return PartitionTableAlterSuggestion(
            False,
            alternatives=(PartitionFallback.REBUILD,),
            reason=(
                "SQL Server has no in-place ALTER of a partitioned table's scheme; "
                "the only route is to drop and recreate the partition function and "
                "scheme, and recreating the scaffolding moves every row"
            ),
            property_reports=reports,
        )
