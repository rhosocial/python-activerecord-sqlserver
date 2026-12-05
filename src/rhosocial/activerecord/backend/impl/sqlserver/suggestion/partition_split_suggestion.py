# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/partition_split_suggestion.py
"""SQL Server's partition split suggestion.

Suggests NEXT USED + SPLIT RANGE, a data-affecting operation the caller opts
into explicitly. The chain is suggested only for RANGE plans whose function and
boundary are known and whose capability probes allow the split.
"""

from __future__ import annotations

from typing import List

from ....expression.bases import BaseExpression
from ....suggestion import PartitionProperty, PartitionRequest, PartitionSplitSuggestion
from ....suggestion.definitions import partition_property_reports
from ..expression.query_parts.partition import SQLServerPartitionFunctionSplitExpression
from ._common import SQLServerPartitionSuggestionBase, _is_range

__all__ = ["SQLServerPartitionSplitSuggestionMixin"]


class SQLServerPartitionSplitSuggestionMixin(SQLServerPartitionSuggestionBase):
    """Suggest NEXT USED + SPLIT RANGE for SQL Server."""

    def suggest_partition_split(self, request: PartitionRequest) -> PartitionSplitSuggestion:
        """Suggest NEXT USED + SPLIT RANGE (a data-affecting operation)."""
        # SQL Server's layout travels in ``table`` (it carries no table name);
        # the boundary being split arrives as the requested source.
        plan = request.table
        function = self._suggestion_function(plan)
        boundary = (
            request.source
            if request.source is not None
            else self._suggestion_boundary(plan, newest=True)
        )
        scheme = self._suggestion_scheme(plan)
        target = self._suggestion_next_used(plan, scheme)

        range_ok = _is_range(request.strategy)
        split_ok = self.supports_split_partition()  # type: ignore[attr-defined]
        table_ok = range_ok and split_ok and function is not None and scheme is not None
        source_ok = range_ok and split_ok and boundary is not None
        target_ok = range_ok and split_ok and target is not None

        reasons = {}
        if not range_ok:
            blocker = "SQL Server partitions by RANGE only"
            reasons[PartitionProperty.TABLE] = blocker
            reasons[PartitionProperty.SOURCE] = blocker
            reasons[PartitionProperty.TARGET] = blocker
        elif not split_ok:
            blocker = "this server version has no SPLIT RANGE support"
            reasons[PartitionProperty.TABLE] = blocker
            reasons[PartitionProperty.SOURCE] = blocker
            reasons[PartitionProperty.TARGET] = blocker
        else:
            if function is None:
                reasons[PartitionProperty.TABLE] = "the plan names no partition function"
            elif scheme is None:
                reasons[PartitionProperty.TABLE] = (
                    "the plan names no scheme to place the new partition on"
                )
            if boundary is None:
                reasons[PartitionProperty.SOURCE] = "the plan names no boundary to split"
            if target is None:
                reasons[PartitionProperty.TARGET] = (
                    "the plan names no target filegroup for NEXT USED"
                )
        reports = partition_property_reports(
            request.requested,
            (
                name
                for name, ok in (
                    (PartitionProperty.TABLE, table_ok),
                    (PartitionProperty.SOURCE, source_ok),
                    (PartitionProperty.TARGET, target_ok),
                )
                if ok
            ),
            reasons,
        )

        if not range_ok:
            return PartitionSplitSuggestion(
                False,
                reason="SQL Server partitions by RANGE only",
                property_reports=reports,
            )
        if not self.supports_split_partition():  # type: ignore[attr-defined]
            return PartitionSplitSuggestion(
                False,
                reason="this server version has no SPLIT RANGE support",
                property_reports=reports,
            )
        if function is None or boundary is None:
            return PartitionSplitSuggestion(
                False,
                reason="the plan names no partition function or boundary to split",
                property_reports=reports,
            )

        operations: List[BaseExpression] = []
        if target is not None:
            operations.append(target)
        operations.append(SQLServerPartitionFunctionSplitExpression(self, function, boundary))
        return PartitionSplitSuggestion(tuple(operations), property_reports=reports)
