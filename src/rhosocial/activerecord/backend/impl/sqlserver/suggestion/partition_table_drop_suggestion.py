# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/partition_table_drop_suggestion.py
"""SQL Server's partition table-drop suggestion.

Suggests dropping the scaffolding in dependency order: scheme first, then
function. No ``DROP TABLE`` is suggested -- moving data out of a table the
scheme is built on is a decision the caller owns.
"""

from __future__ import annotations

from typing import List

from ....expression.bases import BaseExpression
from ....suggestion import PartitionProperty, PartitionRequest, PartitionTableDropSuggestion
from ....suggestion.definitions import partition_property_reports
from ..expression.query_parts.partition import (
    SQLServerDropPartitionFunctionExpression,
    SQLServerDropPartitionSchemeExpression,
)
from ._common import SQLServerPartitionSuggestionBase, _is_range

__all__ = ["SQLServerPartitionTableDropSuggestionMixin"]


class SQLServerPartitionTableDropSuggestionMixin(SQLServerPartitionSuggestionBase):
    """Suggest dropping SQL Server's partition scheme then function."""

    def suggest_partition_table_drop(
        self, request: PartitionRequest
    ) -> PartitionTableDropSuggestion:
        """Suggest dropping the scaffolding: scheme first, then function.

        SQL Server refuses to drop a partition function while a scheme maps it,
        so the order is part of the answer. No ``DROP TABLE`` is suggested:
        dropping the scheme while a table is built on it is refused too, and
        moving every row out would be a data-affecting decision the caller owns.
        """
        # SQL Server's layout travels in ``table`` (it carries no table name).
        plan = request.table
        function = self._suggestion_function(plan)
        scheme = self._suggestion_scheme(plan)

        range_ok = _is_range(request.strategy)
        function_ok = self.supports_partition_function()  # type: ignore[attr-defined]
        scheme_ok = scheme is None or self.supports_partition_scheme()  # type: ignore[attr-defined]
        table_ok = range_ok and function_ok and scheme_ok and function is not None

        if not range_ok:
            reason = "SQL Server partitions by RANGE only"
        elif not function_ok:
            reason = "this server version has no partition functions"
        elif function is None:
            reason = "the plan names no partition function to drop"
        elif not scheme_ok:
            reason = "this server version has no partition schemes"
        else:
            reason = ""
        reports = partition_property_reports(
            request.requested,
            (PartitionProperty.TABLE,) if table_ok else (),
            {PartitionProperty.TABLE: reason},
        )

        if not range_ok:
            return PartitionTableDropSuggestion(False, reason=reason, property_reports=reports)
        if not self.supports_partition_function():  # type: ignore[attr-defined]
            return PartitionTableDropSuggestion(False, reason=reason, property_reports=reports)
        if function is None:
            return PartitionTableDropSuggestion(False, reason=reason, property_reports=reports)

        operations: List[BaseExpression] = []
        if scheme is not None:
            if not self.supports_partition_scheme():  # type: ignore[attr-defined]
                return PartitionTableDropSuggestion(False, reason=reason, property_reports=reports)
            operations.append(SQLServerDropPartitionSchemeExpression(self, scheme))
        operations.append(SQLServerDropPartitionFunctionExpression(self, function))
        return PartitionTableDropSuggestion(tuple(operations), property_reports=reports)
