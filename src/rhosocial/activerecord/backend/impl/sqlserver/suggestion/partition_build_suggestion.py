# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/partition_build_suggestion.py
"""SQL Server's partition build suggestion.

Suggests the function -> scheme -> ON chain for CREATE TABLE time. Real chains
are returned only when the plan names a function, data type and boundaries and
the dialect's capability probes allow each tier; otherwise the explicit
"unsupported" state (``False``).
"""

from __future__ import annotations

from typing import List

from ....expression import Column
from ....expression.bases import BaseExpression
from ....suggestion import PartitionBuildSuggestion, PartitionRequest
from ....suggestion.definitions import partition_property_reports
from ..expression.query_parts.partition import (
    SQLServerPartitionByRangeClause,
    SQLServerPartitionFunctionExpression,
)
from ._common import SQLServerPartitionSuggestionBase, _get, _is_range

__all__ = ["SQLServerPartitionBuildSuggestionMixin"]


class SQLServerPartitionBuildSuggestionMixin(SQLServerPartitionSuggestionBase):
    """Suggest the function -> scheme -> ON chain for SQL Server CREATE TABLE."""

    def suggest_partition_build(self, request: PartitionRequest) -> PartitionBuildSuggestion:
        """Suggest the function -> scheme -> ON chain for CREATE TABLE time."""
        # SQL Server's layout (function, type, boundaries, scheme) is not
        # expressible in the generic scalar fields, so it travels as the
        # request's single definition; ``keys`` have their own field.
        plan = request.definitions[0] if request.definitions else None
        function = self._suggestion_function(plan)
        data_type = _get(plan, "data_type")
        boundaries = _get(plan, "boundaries")
        keys = request.keys
        scheme = self._suggestion_scheme(plan)

        range_ok = _is_range(request.strategy)
        named_keys = isinstance(keys, (list, tuple)) and bool(keys)
        valid_keys = named_keys and all(
            isinstance(key, BaseExpression) or (isinstance(key, str) and bool(key.strip()))
            for key in keys
        )
        definitions_ok = (
            range_ok
            and self.supports_partition_function()  # type: ignore[attr-defined]
            and function is not None
            and isinstance(data_type, str)
            and bool(data_type.strip())
            and isinstance(boundaries, (list, tuple))
            and bool(boundaries)
        )
        keys_ok = (
            definitions_ok
            and valid_keys
            and scheme is not None
            and self.supports_partition_scheme()  # type: ignore[attr-defined]
            and self.supports_partitioned_table_creation()  # type: ignore[attr-defined]
        )
        reasons = {}
        if not range_ok:
            reasons["strategy"] = "SQL Server partitions by RANGE only"
        if not definitions_ok:
            if not range_ok:
                reasons["definitions"] = "SQL Server partitions by RANGE only"
            elif not self.supports_partition_function():
                reasons["definitions"] = "this server version has no partition functions"
            elif function is None:
                reasons["definitions"] = "the plan names no partition function"
            elif not (isinstance(data_type, str) and data_type.strip()):
                reasons["definitions"] = "the plan names no partition-function data type"
            else:
                reasons["definitions"] = "the plan names no boundary values"
        if not keys_ok:
            if not range_ok:
                reasons["keys"] = "SQL Server partitions by RANGE only"
            elif not self.supports_partition_function():
                reasons["keys"] = "this server version has no partition functions"
            elif not definitions_ok:
                reasons["keys"] = reasons["definitions"]
            elif not named_keys:
                reasons["keys"] = "the plan names no partition keys"
            elif not valid_keys:
                reasons["keys"] = "a partition key is not a column or expression"
            elif scheme is None:
                reasons["keys"] = "partition keys need a scheme to be built ON"
            elif not self.supports_partition_scheme():
                reasons["keys"] = "this server version has no partition schemes"
            else:
                reasons["keys"] = "this server version has no partitioned-table creation"
        reports = partition_property_reports(
            request.requested,
            (
                name
                for name, ok in (
                    ("strategy", range_ok),
                    ("keys", keys_ok),
                    ("definitions", definitions_ok),
                )
                if ok
            ),
            reasons,
        )

        if not range_ok:
            return PartitionBuildSuggestion(
                False,
                reason="SQL Server partitions by RANGE only",
                property_reports=reports,
            )
        if not self.supports_partition_function():  # type: ignore[attr-defined]
            return PartitionBuildSuggestion(
                False,
                reason="this server version has no partition functions",
                property_reports=reports,
            )
        if (
            function is None
            or not isinstance(data_type, str)
            or not data_type.strip()
            or not isinstance(boundaries, (list, tuple))
            or not boundaries
        ):
            return PartitionBuildSuggestion(
                False,
                reason=reasons["definitions"],
                property_reports=reports,
            )

        operations: List[BaseExpression] = [
            SQLServerPartitionFunctionExpression(
                self,
                function,
                data_type,
                list(boundaries),
                range_direction=_get(
                    plan,
                    "range_direction",
                    "RIGHT",
                ),
            )
        ]
        if scheme is not None:
            if not self.supports_partition_scheme():  # type: ignore[attr-defined]
                return PartitionBuildSuggestion(
                    False,
                    reason="this server version has no partition schemes",
                    property_reports=reports,
                )
            scheme_expression = self._suggestion_scheme_expression(plan, function)
            if scheme_expression is None:
                return PartitionBuildSuggestion(
                    False,
                    reason="the scheme names no filegroup",
                    property_reports=reports,
                )
            operations.append(scheme_expression)

        if keys:
            if not self.supports_partitioned_table_creation():  # type: ignore[attr-defined]
                return PartitionBuildSuggestion(
                    False,
                    reason="this server version has no partitioned-table creation",
                    property_reports=reports,
                )
            key_nodes: List[BaseExpression] = []
            for key in keys:
                if isinstance(key, BaseExpression):
                    key_nodes.append(key)
                elif isinstance(key, str) and key.strip():
                    key_nodes.append(Column(self, key))
                else:
                    return PartitionBuildSuggestion(
                        False,
                        reason="a partition key is not a column or expression",
                        property_reports=reports,
                    )
            if not key_nodes:
                return PartitionBuildSuggestion(
                    False,
                    reason="the plan names no usable partition key",
                    property_reports=reports,
                )
            if scheme is None:
                return PartitionBuildSuggestion(
                    False,
                    reason="partition keys need a scheme to be built ON",
                    property_reports=reports,
                )
            operations.append(
                SQLServerPartitionByRangeClause(
                    self,
                    key_nodes,
                    scheme,
                    range_direction=_get(plan, "range_direction", "RIGHT"),
                )
            )
        return PartitionBuildSuggestion(tuple(operations), property_reports=reports)
