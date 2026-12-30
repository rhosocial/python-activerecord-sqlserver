# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/partition_build_suggestion.py
"""SQL Server's partition create suggestion.

Suggests the function -> scheme -> ON chain for CREATE TABLE time. Real chains
are returned only when the plan names a function, data type and boundaries and
the dialect's capability probes allow each tier; otherwise the answer is a
typed refusal. A chain also refuses a composite key: the partition function
takes exactly one column, which is the one partitioning fact SQL Server does
not share with MySQL or Oracle.
"""

from __future__ import annotations

from typing import List

from ....expression import Column
from ....expression.bases import BaseExpression
from ....suggestion import PartitionBuildRequest, PartitionBuildSuggestion, PartitionProperty
from ..expression.query_parts.partition import (
    SQLServerPartitionByRangeClause,
    SQLServerPartitionFunctionExpression,
)
from ._common import SQLServerPartitionSuggestionBase, _get, _is_range, _refused, _valued

__all__ = ["SQLServerPartitionBuildSuggestionMixin"]


class SQLServerPartitionBuildSuggestionMixin(SQLServerPartitionSuggestionBase):
    """Suggest the function -> scheme -> ON chain for SQL Server CREATE TABLE."""

    def suggest_partition_build(self, request: PartitionBuildRequest) -> PartitionBuildSuggestion:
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
        # A partition function addresses exactly one column: SQL Server refuses
        # CREATE PARTITION FUNCTION ... (<a>, <b>), so a composite key is refused
        # here instead of being formatted as SQL the server would reject.
        one_key = valid_keys and len(keys) == 1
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
            and one_key
            and scheme is not None
            and self.supports_partition_scheme()  # type: ignore[attr-defined]
            and self.supports_partitioned_table_creation()  # type: ignore[attr-defined]
        )
        reasons = {}
        if not range_ok:
            reasons[PartitionProperty.STRATEGY] = "SQL Server partitions by RANGE only"
        if not definitions_ok:
            if not range_ok:
                reasons[PartitionProperty.DEFINITIONS] = "SQL Server partitions by RANGE only"
            elif not self.supports_partition_function():
                reasons[PartitionProperty.DEFINITIONS] = (
                    "this server version has no partition functions"
                )
            elif function is None:
                reasons[PartitionProperty.DEFINITIONS] = "the plan names no partition function"
            elif not (isinstance(data_type, str) and data_type.strip()):
                reasons[PartitionProperty.DEFINITIONS] = (
                    "the plan names no partition-function data type"
                )
            else:
                reasons[PartitionProperty.DEFINITIONS] = "the plan names no boundary values"
        if not keys_ok:
            if not range_ok:
                reasons[PartitionProperty.KEYS] = "SQL Server partitions by RANGE only"
            elif not self.supports_partition_function():
                reasons[PartitionProperty.KEYS] = "this server version has no partition functions"
            elif not definitions_ok:
                reasons[PartitionProperty.KEYS] = reasons[PartitionProperty.DEFINITIONS]
            elif not named_keys:
                reasons[PartitionProperty.KEYS] = "the plan names no partition keys"
            elif not valid_keys:
                reasons[PartitionProperty.KEYS] = "a partition key is not a column or expression"
            elif len(keys) > 1:
                reasons[PartitionProperty.KEYS] = (
                    "a SQL Server partition function takes one column, not a composite key"
                )
            elif scheme is None:
                reasons[PartitionProperty.KEYS] = "partition keys need a scheme to be built ON"
            elif not self.supports_partition_scheme():
                reasons[PartitionProperty.KEYS] = "this server version has no partition schemes"
            else:
                reasons[PartitionProperty.KEYS] = (
                    "this server version has no partitioned-table creation"
                )
        honoured = tuple(
            name
            for name, ok in (
                (PartitionProperty.STRATEGY, range_ok),
                (PartitionProperty.KEYS, keys_ok),
                (PartitionProperty.DEFINITIONS, definitions_ok),
            )
            if ok
        )

        if not range_ok:
            return _refused(
                request,
                PartitionBuildSuggestion,
                honoured=honoured,
                reasons=reasons,
            )
        if not self.supports_partition_function():  # type: ignore[attr-defined]
            return _refused(
                request,
                PartitionBuildSuggestion,
                honoured=honoured,
                reasons=reasons,
            )
        if (
            function is None
            or not isinstance(data_type, str)
            or not data_type.strip()
            or not isinstance(boundaries, (list, tuple))
            or not boundaries
        ):
            return _refused(
                request,
                PartitionBuildSuggestion,
                honoured=honoured,
                reasons=reasons,
            )

        operations: List[BaseExpression] = [
            SQLServerPartitionFunctionExpression(
                self,
                function,
                data_type,
                list(boundaries),
                range_direction=_get(plan, "range_direction", "RIGHT"),
            )
        ]
        if scheme is not None:
            if not self.supports_partition_scheme():  # type: ignore[attr-defined]
                return _refused(
                    request,
                    PartitionBuildSuggestion,
                    honoured=honoured,
                    reasons={
                        PartitionProperty.KEYS: "this server version has no partition schemes"
                    },
                )
            scheme_expression = self._suggestion_scheme_expression(plan, function)
            if scheme_expression is None:
                return _refused(
                    request,
                    PartitionBuildSuggestion,
                    honoured=honoured,
                    reasons={PartitionProperty.KEYS: "the scheme names no filegroup"},
                )
            operations.append(scheme_expression)

        if keys:
            if not self.supports_partitioned_table_creation():  # type: ignore[attr-defined]
                return _refused(
                    request,
                    PartitionBuildSuggestion,
                    honoured=honoured,
                    reasons={
                        PartitionProperty.KEYS: (
                            "this server version has no partitioned-table creation"
                        )
                    },
                )
            key_nodes: List[BaseExpression] = []
            for key in keys:
                if isinstance(key, BaseExpression):
                    key_nodes.append(key)
                elif isinstance(key, str) and key.strip():
                    key_nodes.append(Column(self, key))
                else:
                    return _refused(
                        request,
                        PartitionBuildSuggestion,
                        honoured=honoured,
                        reasons={
                            PartitionProperty.KEYS: (
                                "a partition key is not a column or expression"
                            )
                        },
                    )
            if not key_nodes:
                return _refused(
                    request,
                    PartitionBuildSuggestion,
                    honoured=honoured,
                    reasons={PartitionProperty.KEYS: "the plan names no usable partition key"},
                )
            if len(key_nodes) > 1:
                return _refused(
                    request,
                    PartitionBuildSuggestion,
                    honoured=honoured,
                    reasons={
                        PartitionProperty.KEYS: (
                            "a SQL Server partition function takes one column, "
                            "not a composite key"
                        )
                    },
                )
            if scheme is None:
                return _refused(
                    request,
                    PartitionBuildSuggestion,
                    honoured=honoured,
                    reasons={PartitionProperty.KEYS: "partition keys need a scheme to be built ON"},
                )
            operations.append(
                SQLServerPartitionByRangeClause(
                    self,
                    key_nodes,
                    scheme,
                    range_direction=_get(plan, "range_direction", "RIGHT"),
                )
            )
        return _valued(request, PartitionBuildSuggestion, operations, honoured=honoured)
