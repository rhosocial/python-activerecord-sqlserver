# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/partition_retention_suggestion.py
"""SQL Server's partition retention suggestion.

A boundary qualifies when it is less than or equal to the cutoff: SQL Server's
function boundary is the upper bound of the partition on its left in both RANGE
LEFT and RANGE RIGHT. Removal is a MERGE, never a DROP PARTITION, and moving
rows is inherent to the operation.
"""

from __future__ import annotations

from typing import Any, List, Sequence

from ....suggestion import PartitionProperty, PartitionRequest, PartitionRetentionSuggestion
from ....suggestion.definitions import partition_property_reports
from ..expression.query_parts.partition import SQLServerPartitionFunctionMergeExpression
from ._common import SQLServerPartitionSuggestionBase, _coerce_boundary, _get, _is_range

__all__ = ["SQLServerPartitionRetentionSuggestionMixin"]


class SQLServerPartitionRetentionSuggestionMixin(SQLServerPartitionSuggestionBase):
    """Suggest one MERGE RANGE per boundary at or before the cutoff."""

    def suggest_partition_retention(
        self, request: PartitionRequest
    ) -> PartitionRetentionSuggestion:
        """Suggest one MERGE RANGE per boundary at or before the cutoff.

        SQL Server's function boundary is the upper bound of the partition on
        its left in both RANGE LEFT and RANGE RIGHT, so a boundary qualifies
        when it is less than or equal to the cutoff. Removal is a MERGE, never
        a DROP PARTITION, and moving rows is inherent to the operation.
        """
        # SQL Server's layout travels in ``table`` (it carries no table name);
        # the retirement threshold arrives as the request's cutoff.
        plan = request.table
        function = self._suggestion_function(plan)
        data_type = _get(plan, "data_type")
        boundaries = _get(plan, "boundaries")
        cutoff = request.cutoff if request.cutoff is not None else _get(plan, "cutoff")

        range_ok = _is_range(request.strategy)
        merge_ok = self.supports_merge_partition()  # type: ignore[attr-defined]
        shape_ok = (
            isinstance(data_type, str)
            and bool(data_type.strip())
            and isinstance(boundaries, (list, tuple))
            and bool(boundaries)
        )
        comparable = shape_ok and cutoff is not None
        if comparable:
            try:
                _coerce_boundary(data_type, cutoff)
                for boundary in boundaries:
                    _coerce_boundary(data_type, boundary)
            except (TypeError, ValueError, ArithmeticError):
                comparable = False
        definitions_ok = range_ok and merge_ok and shape_ok and (cutoff is None or comparable)
        table_ok = range_ok and merge_ok and function is not None
        cutoff_ok = range_ok and merge_ok and cutoff is not None

        reasons = {}
        if not range_ok:
            blocker = "SQL Server partitions by RANGE only"
            reasons[PartitionProperty.STRATEGY] = blocker
            reasons[PartitionProperty.CUTOFF] = blocker
            reasons[PartitionProperty.DEFINITIONS] = blocker
            reasons[PartitionProperty.TABLE] = blocker
        elif not merge_ok:
            blocker = "this server version has no MERGE RANGE support"
            reasons[PartitionProperty.STRATEGY] = blocker
            reasons[PartitionProperty.CUTOFF] = blocker
            reasons[PartitionProperty.DEFINITIONS] = blocker
            reasons[PartitionProperty.TABLE] = blocker
        else:
            if function is None:
                reasons[PartitionProperty.TABLE] = "the plan names no partition function"
            if cutoff is None:
                reasons[PartitionProperty.CUTOFF] = "the plan names no cutoff"
            if not (isinstance(data_type, str) and data_type.strip()):
                reasons[PartitionProperty.DEFINITIONS] = (
                    "the plan names no partition-function data type"
                )
            elif not (isinstance(boundaries, (list, tuple)) and boundaries):
                reasons[PartitionProperty.DEFINITIONS] = "the plan names no boundary values"
            elif cutoff is not None and not comparable:
                reasons[PartitionProperty.DEFINITIONS] = (
                    "a boundary or the cutoff cannot be compared with the partition type"
                )
        reports = partition_property_reports(
            request.requested,
            (
                name
                for name, ok in (
                    (PartitionProperty.STRATEGY, range_ok),
                    (PartitionProperty.CUTOFF, cutoff_ok),
                    (PartitionProperty.DEFINITIONS, definitions_ok),
                    (PartitionProperty.TABLE, table_ok),
                )
                if ok
            ),
            reasons,
        )

        if not range_ok:
            return PartitionRetentionSuggestion(
                False,
                reason="SQL Server partitions by RANGE only",
                property_reports=reports,
            )
        if not self.supports_merge_partition():  # type: ignore[attr-defined]
            return PartitionRetentionSuggestion(
                False,
                reason="this server version has no MERGE RANGE support",
                property_reports=reports,
            )
        if (
            function is None
            or not isinstance(data_type, str)
            or not data_type.strip()
            or not isinstance(boundaries, (list, tuple))
            or cutoff is None
        ):
            return PartitionRetentionSuggestion(
                False,
                reason=reasons.get(
                    PartitionProperty.DEFINITIONS, "the retention plan is incomplete"
                ),
                property_reports=reports,
            )

        try:
            threshold = _coerce_boundary(data_type, cutoff)
            candidates: List[Any] = [
                boundary
                for boundary in boundaries
                if _coerce_boundary(data_type, boundary) <= threshold
            ]
        except (TypeError, ValueError, ArithmeticError):
            return PartitionRetentionSuggestion(
                False,
                reason="a boundary or the cutoff cannot be compared with the partition type",
                property_reports=reports,
            )

        if not candidates:
            return PartitionRetentionSuggestion(None, property_reports=reports)
        operations: Sequence[SQLServerPartitionFunctionMergeExpression] = tuple(
            SQLServerPartitionFunctionMergeExpression(self, function, boundary)
            for boundary in candidates
        )
        return PartitionRetentionSuggestion(tuple(operations), property_reports=reports)
