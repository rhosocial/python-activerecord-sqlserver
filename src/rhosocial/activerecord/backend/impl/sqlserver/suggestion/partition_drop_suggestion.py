# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/partition_drop_suggestion.py
"""SQL Server's partition drop suggestion.

SQL Server has no ``DROP PARTITION``: removing a boundary is a ``MERGE RANGE``
on the partition function. The answer is the explicit "unsupported" state
(``False``) for other strategies, ``None`` when no boundary is known, and a
real expression chain otherwise.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ....suggestion import PartitionDropSuggestion
from ....suggestion.definitions import partition_property_reports
from ..expression.query_parts.partition import SQLServerPartitionFunctionMergeExpression
from ._common import SQLServerPartitionSuggestionBase, _is_range

if TYPE_CHECKING:  # pragma: no cover
    from ....expression.statements import PartitionByClause

__all__ = ["SQLServerPartitionDropSuggestionMixin"]


class SQLServerPartitionDropSuggestionMixin(SQLServerPartitionSuggestionBase):
    """Suggest MERGE RANGE, since SQL Server has no DROP PARTITION."""

    def suggest_partition_drop(
        self,
        strategy: "PartitionByClause",
        plan: object,
    ) -> PartitionDropSuggestion:
        """Suggest MERGE RANGE: SQL Server has no DROP PARTITION."""
        function = self._suggestion_function(plan)
        boundary = self._suggestion_boundary(plan, newest=False)

        range_ok = _is_range(strategy)
        merge_ok = self.supports_merge_partition()  # type: ignore[attr-defined]
        table_ok = range_ok and merge_ok and function is not None
        names_ok = range_ok and merge_ok and boundary is not None

        reasons = {}
        if not range_ok:
            blocker = "SQL Server partitions by RANGE only"
            reasons["table"] = blocker
            reasons["names"] = blocker
        elif not merge_ok:
            blocker = "this server version has no MERGE RANGE support"
            reasons["table"] = blocker
            reasons["names"] = blocker
        else:
            if function is None:
                reasons["table"] = "the plan names no partition function"
            if boundary is None:
                reasons["names"] = "the plan names no boundary to merge"
        reports = partition_property_reports(
            ("table", "names"),
            (name for name, ok in (("table", table_ok), ("names", names_ok)) if ok),
            reasons,
        )

        if not _is_range(strategy):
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
