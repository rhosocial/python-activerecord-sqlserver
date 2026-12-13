# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/partition_merge_suggestion.py
"""SQL Server's partition merge suggestion.

Suggests MERGE RANGE, a data-affecting operation the caller opts into
explicitly. The answer is the explicit "unsupported" state (``False``) for
other strategies and a real expression chain for a known RANGE boundary.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionMergeRequest,
    PartitionMergeSuggestion,
    PartitionProperty,
)
from ..expression.query_parts.partition import SQLServerPartitionFunctionMergeExpression
from ._common import SQLServerPartitionSuggestionBase, _is_range, _refused, _valued

__all__ = ["SQLServerPartitionMergeSuggestionMixin"]


class SQLServerPartitionMergeSuggestionMixin(SQLServerPartitionSuggestionBase):
    """Suggest MERGE RANGE for SQL Server."""

    def suggest_partition_merge(self, request: PartitionMergeRequest) -> PartitionMergeSuggestion:
        """Suggest MERGE RANGE (a data-affecting operation)."""
        # SQL Server's layout travels in ``table`` (it carries no table name);
        # the boundary being merged arrives as the requested source.
        plan = request.table
        function = self._suggestion_function(plan)
        boundary = (
            request.source
            if request.source is not None
            else self._suggestion_boundary(plan, newest=False)
        )

        range_ok = _is_range(request.strategy)
        reasons = {}
        if not range_ok:
            reasons[PartitionProperty.STRATEGY] = "SQL Server partitions by RANGE only"
        honoured = (PartitionProperty.STRATEGY,) if range_ok else ()
        if not range_ok or not self.supports_merge_partition():  # type: ignore[attr-defined]
            return _refused(
                request,
                PartitionMergeSuggestion,
                honoured=honoured,
                reasons=reasons,
            )
        if function is None or boundary is None:
            reasons[PartitionProperty.SOURCE] = (
                "the plan names no partition function or boundary to merge"
            )
            return _refused(
                request,
                PartitionMergeSuggestion,
                honoured=honoured,
                reasons=reasons,
            )
        return _valued(
            request,
            PartitionMergeSuggestion,
            (SQLServerPartitionFunctionMergeExpression(self, function, boundary),),
            honoured=honoured,
        )
