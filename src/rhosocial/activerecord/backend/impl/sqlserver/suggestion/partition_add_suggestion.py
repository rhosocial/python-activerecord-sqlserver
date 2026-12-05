# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/partition_add_suggestion.py
"""SQL Server's partition add suggestion.

SQL Server has no ``ADD PARTITION``: a boundary is added with ``NEXT USED``
followed by ``SPLIT RANGE``. The chain is suggested only for RANGE plans whose
function and boundary are known and whose capability probes allow the split.
"""

from __future__ import annotations

from typing import List

from ....expression.bases import BaseExpression
from ....suggestion import PartitionAddSuggestion, PartitionProperty, PartitionRequest
from ....suggestion.definitions import partition_property_reports
from ..expression.query_parts.partition import SQLServerPartitionFunctionSplitExpression
from ._common import SQLServerPartitionSuggestionBase, _is_range

__all__ = ["SQLServerPartitionAddSuggestionMixin"]


class SQLServerPartitionAddSuggestionMixin(SQLServerPartitionSuggestionBase):
    """Suggest NEXT USED + SPLIT RANGE as SQL Server's way to add a partition."""

    def suggest_partition_add(self, request: PartitionRequest) -> PartitionAddSuggestion:
        """Suggest NEXT USED + SPLIT RANGE: SQL Server's way to add a partition."""
        # SQL Server's layout travels as the request's single definition.
        plan = request.definitions[0] if request.definitions else None
        function = self._suggestion_function(plan)
        boundary = self._suggestion_boundary(plan, newest=True)
        scheme = self._suggestion_scheme(plan)

        range_ok = _is_range(request.strategy)
        split_ok = self.supports_split_partition()  # type: ignore[attr-defined]
        definitions_ok = range_ok and split_ok and function is not None and boundary is not None
        table_ok = (
            range_ok
            and split_ok
            and function is not None
            and self._suggestion_next_used(plan, scheme) is not None
        )

        reasons = {}
        if not range_ok:
            blocker = "SQL Server has no partition mechanism for strategies other than RANGE"
            reasons[PartitionProperty.DEFINITIONS] = blocker
            reasons[PartitionProperty.TABLE] = blocker
        elif not split_ok:
            blocker = "this server version has no SPLIT RANGE support"
            reasons[PartitionProperty.DEFINITIONS] = blocker
            reasons[PartitionProperty.TABLE] = blocker
        else:
            if function is None:
                reasons[PartitionProperty.DEFINITIONS] = "the plan names no partition function"
                reasons[PartitionProperty.TABLE] = "the plan names no partition function"
            else:
                if boundary is None:
                    reasons[PartitionProperty.DEFINITIONS] = "the plan names no boundary to add"
                if scheme is None:
                    reasons[PartitionProperty.TABLE] = (
                        "the plan names no scheme for NEXT USED placement"
                    )
                elif self._suggestion_next_used(plan, scheme) is None:
                    reasons[PartitionProperty.TABLE] = "the plan names no filegroup for NEXT USED"
        reports = partition_property_reports(
            request.requested,
            (
                name
                for name, ok in (
                    (PartitionProperty.TABLE, table_ok),
                    (PartitionProperty.DEFINITIONS, definitions_ok),
                )
                if ok
            ),
            reasons,
        )

        if not range_ok:
            return PartitionAddSuggestion(
                False,
                reason="SQL Server has no partition mechanism for strategies other than RANGE",
                property_reports=reports,
            )
        if not self.supports_split_partition():  # type: ignore[attr-defined]
            return PartitionAddSuggestion(
                False,
                reason="this server version has no SPLIT RANGE support",
                property_reports=reports,
            )
        if function is None or boundary is None:
            return PartitionAddSuggestion(
                False,
                reason="the plan names no partition function or boundary to split",
                property_reports=reports,
            )

        operations: List[BaseExpression] = []
        next_used = self._suggestion_next_used(plan, scheme)
        if next_used is not None:
            operations.append(next_used)
        operations.append(SQLServerPartitionFunctionSplitExpression(self, function, boundary))
        return PartitionAddSuggestion(tuple(operations), property_reports=reports)
