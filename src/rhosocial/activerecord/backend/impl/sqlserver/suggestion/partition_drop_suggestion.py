# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/partition_drop_suggestion.py
"""SQL Server's partition drop suggestion.

SQL Server has no ``DROP PARTITION``: removing a boundary is a ``MERGE RANGE``
on the partition function. Other strategies and a missing function are typed
refusals; a plan with no known boundary is a satisfied no-action, because there
is nothing to remove.
"""

from __future__ import annotations

from ....suggestion import PartitionDropRequest, PartitionDropSuggestion, PartitionProperty
from ..expression.query_parts.partition import SQLServerPartitionFunctionMergeExpression
from ._common import SQLServerPartitionSuggestionBase, _is_range, _no_action, _refused, _valued

__all__ = ["SQLServerPartitionDropSuggestionMixin"]


class SQLServerPartitionDropSuggestionMixin(SQLServerPartitionSuggestionBase):
    """Suggest MERGE RANGE, since SQL Server has no DROP PARTITION."""

    def suggest_partition_drop(self, request: PartitionDropRequest) -> PartitionDropSuggestion:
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
        honoured = tuple(
            name
            for name, ok in (
                (PartitionProperty.TABLE, table_ok),
                (PartitionProperty.NAMES, names_ok),
            )
            if ok
        )

        if not range_ok or not merge_ok or function is None:
            return _refused(
                request,
                PartitionDropSuggestion,
                honoured=honoured,
                reasons=reasons,
            )
        if boundary is None:
            return _no_action(
                request,
                PartitionDropSuggestion,
                honoured=honoured,
                reasons={PartitionProperty.NAMES: "the plan names no boundary to merge"},
            )
        return _valued(
            request,
            PartitionDropSuggestion,
            (SQLServerPartitionFunctionMergeExpression(self, function, boundary),),
            honoured=honoured,
        )
