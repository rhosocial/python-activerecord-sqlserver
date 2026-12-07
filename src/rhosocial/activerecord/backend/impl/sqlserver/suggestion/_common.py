# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/_common.py
"""Shared helpers and the common base for SQL Server's partition suggestion mixins.

The ``suggest_partition_*`` mixins are split one-per-file, but they all read the
same opaque ``plan`` shape and build their expression chains from the same
nodes. The plan readers and boundary-comparison helpers live here so there is a
single source for how SQL Server interprets a suggestion plan; each mixin keeps
only its own ``suggest_partition_<x>()`` method and the imports that method
needs.

This module also owns the private value helpers that build core's per-operation
suggestion values. They add no decision of their own: a backend method chooses
the status, state, operations, alternatives and honoured properties, and these
helpers only assemble that choice into the one frozen value class of the
operation.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, Optional

from ....suggestion import (
    PartitionOperation,
    PartitionProperty,
    SuggestionAnswerStatus,
    SuggestionValueState,
    partition_property_reports,
)
from ..expression.query_parts.partition import (
    SQLServerPartitionSchemeExpression,
    SQLServerPartitionSchemeNextUsedExpression,
)

__all__ = ["SQLServerPartitionSuggestionBase"]

# SQL Server's partition-function types grouped by the comparison they allow.
# The base spelling is enough: DECIMAL(10, 2) compares like DECIMAL and
# NVARCHAR(50) like text.
_INT_TYPES = frozenset({"tinyint", "smallint", "int", "bigint"})
_NUMBER_TYPES = frozenset({"decimal", "numeric", "money", "smallmoney", "float", "real"})
_DATETIME_TYPES = frozenset({"datetime", "datetime2", "smalldatetime", "datetimeoffset"})


def _get(plan: Any, name: str, default: Any = None) -> Any:
    """Read one field from a mapping-shaped or attribute-shaped plan."""
    if plan is None:
        return default
    if isinstance(plan, Mapping):
        return plan.get(name, default)
    return getattr(plan, name, default)


def _word(strategy: Any) -> str:
    """Normalise a strategy clause, member or spelling to an upper-case word.

    A strategy now arrives as a ``PartitionByClause`` node whose fixed word is
    carried in ``.word``/``.method``. The enum and plain-string spellings are
    still read so callers using the previous form keep working.
    """
    value = getattr(strategy, "word", None)
    if value is None:
        value = getattr(strategy, "method", None)
    if value is None:
        value = getattr(strategy, "value", strategy)
    return str(value).strip().upper()


def _is_range(strategy: Any) -> bool:
    return _word(strategy) == "RANGE"


def _boundary_family(data_type: Any) -> str:
    """Group a partition-function type into the comparison it supports."""
    base = str(data_type).split("(", 1)[0].strip().lower()
    if base == "date":
        return "date"
    if base in _DATETIME_TYPES:
        return "datetime"
    if base == "time":
        return "time"
    if base in _INT_TYPES:
        return "int"
    if base in _NUMBER_TYPES:
        return "number"
    return "text"


def _trim_iso_fraction(text: str) -> str:
    """Keep at most six fractional digits, as pre-3.11 parsers require."""
    dot = text.find(".")
    if dot < 0:
        return text
    end = dot + 1
    while end < len(text) and text[end].isdigit():
        end += 1
    digits = text[dot + 1 : end]
    if len(digits) <= 6:
        return text
    return f"{text[:dot + 1]}{digits[:6]}{text[end:]}"


def _coerce_boundary(data_type: Any, value: Any) -> Any:
    """Read *value* as the comparand for a function of *data_type*.

    The catalogue reads boundaries back as text, but a plan carries native
    values. Both spellings are accepted here so retention can compare the two.
    A ``datetimeoffset`` is compared by wall-clock time: retention is a date
    decision and an offset the caller did not supply has no better meaning.
    """
    family = _boundary_family(data_type)
    if family == "date":
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        return date.fromisoformat(str(value)[:10])
    if family == "datetime":
        if isinstance(value, datetime):
            parsed = value
        elif isinstance(value, date):
            parsed = datetime.combine(value, time.min)
        else:
            parsed = datetime.fromisoformat(_trim_iso_fraction(str(value)).replace("Z", "+00:00"))
        return parsed.replace(tzinfo=None) if parsed.tzinfo is not None else parsed
    if family == "time":
        if isinstance(value, time):
            return value
        return time.fromisoformat(_trim_iso_fraction(str(value)).replace("Z", "+00:00"))
    if family == "int":
        return int(value)
    if family == "number":
        return Decimal(str(value))
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


def _valued(request, suggestion_class, operations, honoured=()):
    """Build one operation's satisfied, valued answer."""
    return suggestion_class(
        status=SuggestionAnswerStatus.SATISFIED,
        state=SuggestionValueState.VALUED,
        operations=tuple(operations),
        property_reports=partition_property_reports(request.requested, honoured),
    )


def _no_action(request, suggestion_class, honoured=(), reasons=None):
    """Build a satisfied answer for which no statement is necessary."""
    return suggestion_class(
        status=SuggestionAnswerStatus.SATISFIED,
        state=SuggestionValueState.ABSENT,
        property_reports=partition_property_reports(request.requested, honoured, reasons),
    )


def _refused(request, suggestion_class, alternatives=None, honoured=(), reasons=None):
    """Build an absent refusal whose alternatives are partition operations.

    Omitting ``alternatives`` means "ask for this operation again with the
    missing or corrected input". A backend names a different operation when it
    has one to offer for the same intent.
    """
    if alternatives is None:
        alternatives = (request.operation,)
    report_reasons = {
        name: "SQL Server cannot honour this property for the requested operation"
        for name in request.requested
    }
    report_reasons.update(reasons or {})
    return suggestion_class(
        status=SuggestionAnswerStatus.REFUSED,
        state=SuggestionValueState.ABSENT,
        alternatives=tuple(PartitionOperation(item) for item in alternatives),
        property_reports=partition_property_reports(request.requested, honoured, report_reasons),
    )


class SQLServerPartitionSuggestionBase:
    """Plan readers shared by SQL Server's partition suggestion mixins."""

    def _suggestion_function(self, plan: Any) -> Optional[str]:
        function = _get(plan, "function")
        if not isinstance(function, str) or not function.strip():
            return None
        return function

    def _suggestion_scheme(self, plan: Any) -> Optional[str]:
        scheme = _get(plan, "scheme")
        if not isinstance(scheme, str) or not scheme.strip():
            return None
        return scheme

    def _suggestion_scheme_expression(
        self, plan: Any, function: str
    ) -> Optional[SQLServerPartitionSchemeExpression]:
        scheme = self._suggestion_scheme(plan)
        if scheme is None:
            return None
        filegroups = _get(plan, "filegroups") or ()
        all_filegroup = _get(plan, "all_filegroup")
        if not filegroups and not all_filegroup:
            return None
        return SQLServerPartitionSchemeExpression(
            self,
            scheme,
            function,
            list(filegroups),
            all_filegroup=all_filegroup,
        )

    def _suggestion_boundary(self, plan: Any, *, newest: bool) -> Any:
        boundary = _get(plan, "boundary")
        if boundary is not None:
            return boundary
        boundaries = _get(plan, "boundaries") or ()
        if isinstance(boundaries, (list, tuple)) and boundaries:
            return boundaries[-1] if newest else boundaries[0]
        return None

    def _suggestion_next_used(
        self, plan: Any, scheme: Optional[str]
    ) -> Optional[SQLServerPartitionSchemeNextUsedExpression]:
        """The ``NEXT USED`` a SPLIT consumes, when the plan names a scheme."""
        if scheme is None:
            return None
        filegroup = _get(plan, "next_filegroup")
        if filegroup is None:
            filegroups = _get(plan, "filegroups") or ()
            if isinstance(filegroups, (list, tuple)) and filegroups:
                filegroup = filegroups[-1]
            else:
                filegroup = _get(plan, "all_filegroup")
        if not isinstance(filegroup, str) or not filegroup.strip():
            return None
        return SQLServerPartitionSchemeNextUsedExpression(self, scheme, filegroup)

    @staticmethod
    def _one_target(value: Any) -> Any:
        """Unwrap the one table carried by an exchange/attach target tuple."""
        if value is None:
            return None
        if isinstance(value, (list, tuple)):
            return value[0] if len(value) == 1 else value
        return value

    @staticmethod
    def _table_name(value: Any) -> Optional[str]:
        """A table name from an opaque plan field or an expression Table."""
        if isinstance(value, str):
            return value if value.strip() else None
        if value is None:
            return None
        name = getattr(value, "name", None)
        return name if isinstance(name, str) and name.strip() else None

    @staticmethod
    def _table_schema(value: Any) -> Optional[str]:
        """A schema from an opaque plan field or an expression Table."""
        if isinstance(value, Mapping):
            schema = value.get("schema")
            return schema if isinstance(schema, str) and schema.strip() else None
        schema = getattr(value, "schema_name", None)
        return schema if isinstance(schema, str) and schema.strip() else None

    def _suggestion_switch(self, request) -> dict:
        """Collect the names and partition numbers a SWITCH statement needs.

        SQL Server's layout travels in ``request.table`` as an opaque plan; the
        standalone table travels in ``request.target``. Neither is a generic
        scalar field, so this reader is the one place that interprets them. A
        partition number may be named explicitly in ``request.names``; a
        partition *name* is not a number and is refused by the caller.
        """
        plan = request.table
        source = self._table_name(_get(plan, "table", plan))
        source_schema = self._table_schema(_get(plan, "table", plan))
        if source is None and isinstance(plan, Mapping):
            source_schema = plan.get("schema", source_schema)
        source_partition = _get(plan, "source_partition")
        if isinstance(source_partition, str) and source_partition.isdigit():
            source_partition = int(source_partition)

        target = self._one_target(request.target)
        target_table = _get(plan, "target_table")
        target_schema = _get(plan, "target_schema")
        target_partition = _get(plan, "target_partition")
        if isinstance(target, Mapping):
            target_table = _get(target, "table", target_table)
            target_schema = _get(target, "schema", target_schema)
            target_partition = _get(target, "partition", target_partition)
        else:
            named = self._table_name(target)
            if named is not None:
                target_table = named
                target_schema = self._table_schema(target)
        if isinstance(target_partition, str) and target_partition.isdigit():
            target_partition = int(target_partition)

        if request.names:
            named = str(request.names[0])
            if named.isdigit():
                source_partition = int(named)

        return {
            "table": source,
            "schema": source_schema,
            "source_partition": source_partition,
            "target_table": target_table,
            "target_schema": target_schema,
            "target_partition": target_partition,
        }
