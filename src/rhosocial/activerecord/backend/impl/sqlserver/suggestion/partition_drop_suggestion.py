# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/partition_drop_suggestion.py
"""SQL Server's partition drop suggestion.

SQL Server has no ``DROP PARTITION``: removing a boundary is a ``MERGE RANGE``
on the partition function. The answer is the explicit "unsupported" state
(``False``) for other strategies, ``None`` when no boundary is known, and a
real expression chain otherwise.
"""

from __future__ import annotations

from ....suggestion import PartitionDropSuggestion, PartitionProperty, PartitionRequest
from ....suggestion.definitions import partition_property_reports
from ..expression.query_parts.partition import SQLServerPartitionFunctionMergeExpression
from ._common import SQLServerPartitionSuggestionBase, _is_range

__all__ = ["SQLServerPartitionDropSuggestionMixin"]


class SQLServerPartitionDropSuggestionMixin(SQLServerPartitionSuggestionBase):
    """Suggest MERGE RANGE, since SQL Server has no DROP PARTITION."""

    def suggest_partition_drop(self, request: PartitionRequest) -> PartitionDropSuggestion:
        """Suggest MERGE RANGE: SQL Server has no DROP PARTITION."""
        # SQL Server's layout travels in ``table`` (it carries no table name);
        # the boundary being merged arrives as the requested partition name.
        plan = request.table
        function = self._suggestion_function(plan)
        boundary = (
            request.names[0] if request.names else self._suggestion_boundary(plan, newest=False)
        )

        range_ok = _is_range(request.strategy)
        merge_ok = self.supports_merge_partition()  # type: ignore[attr-defined]
        table_ok = range_ok and merge_ok and function is not None
        names_ok = range_ok and merge_ok and boundary is not None

        reasons = {}
        if not range_ok:
            blocker = "SQL Server partitions by RANGE only"
            reasons[PartitionProperty.TABLE] = blocker
            reasons[PartitionProperty.NAMES] = blocker
        elif not merge_ok:
            blocker = "this server version has no MERGE RANGE support"
            reasons[PartitionProperty.TABLE] = blocker
            reasons[PartitionProperty.NAMES] = blocker
        else:
            if function is None:
                reasons[PartitionProperty.TABLE] = "the plan names no partition function"
            if boundary is None:
                reasons[PartitionProperty.NAMES] = "the plan names no boundary to merge"
        reports = partition_property_reports(
            request.requested,
            (
                name
                for name, ok in (
                    (PartitionProperty.TABLE, table_ok),
                    (PartitionProperty.NAMES, names_ok),
                )
                if ok
            ),
            reasons,
        )

        if not range_ok:
            return PartitionDropSuggestion(
                False,
                reason="SQL Server partitions by RANGE only",
                property_reports=reports,
            )
        if not self.supports_merge_partition():  # type: ignore[attr-defined]
            return PartitionDropSuggestion(
                False,
                reason="this server version has no MERGE RANGE support",
                property_reports=reports,
            )
        if function is None:
            return PartitionDropSuggestion(
                False,
                reason="the plan names no partition function to merge",
                property_reports=reports,
            )
        if boundary is None:
            return PartitionDropSuggestion(None, property_reports=reports)
        return PartitionDropSuggestion(
            (SQLServerPartitionFunctionMergeExpression(self, function, boundary),),
            property_reports=reports,
        )
