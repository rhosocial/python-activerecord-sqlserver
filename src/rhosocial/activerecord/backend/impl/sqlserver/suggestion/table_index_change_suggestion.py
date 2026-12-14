# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/table_index_change_suggestion.py
"""SQL Server's table-index-change suggestion.

On disk-based tables T-SQL has no ``ALTER TABLE ... ADD/DROP INDEX``: Microsoft
Learn (``ALTER TABLE (Transact-SQL)``, ALTER INDEX / ADD / INDEX) states that
``ALTER TABLE ... ADD``/``DROP``/``ALTER INDEX`` is "supported only for
memory-optimized tables". The honest nodes for a normal table are the
standalone ``CREATE INDEX`` / ``DROP INDEX`` statements, which this dialect
renders as ``CREATE INDEX [ix] ON [t] (...)`` and ``DROP INDEX [ix] ON [t]``.
One statement per index; the core ``AddIndexAction`` / ``DropIndexAction``
ALTER TABLE actions are deliberately not used.

A frozen index projection carries its name, columns and flags, so a plain
index can be rebuilt from it. A partial index's ``WHERE`` predicate and SQL
Server's memory-optimized ``BUCKET_COUNT`` options cannot be reconstructed from
the frozen form (the former reduces to an opaque ``repr``, the latter has no
home in the generic ``CreateIndexStatement``). The enriched request also
carries live ``IndexDefinition`` declarations, so a change that needs one of
those values reuses the live node's own expression instead of rebuilding it
from a projection that cannot state it. Options the dialect actually spells --
CLUSTERED / NONCLUSTERED, UNIQUE and INCLUDE -- come from that node. Anything
that would require inventing SQL (``BUCKET_COUNT``, an opaque predicate, IF
NOT EXISTS or CONCURRENTLY) is refused. A request with no difference between
its two sides answers ``satisfied/absent``.
"""

from __future__ import annotations

from typing import Any, List, Optional

from ....expression.bases import BaseExpression
from ....expression.objects import Index, Table
from ....expression.statements import CreateIndexStatement, DropIndexStatement
from ....expression.statements.ddl_table import IndexDefinition
from ....suggestion import (
    ChangePointFallback,
    TableIndexChangeRequest,
    TableIndexChangeSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
)
from ....suggestion.definitions.change_plan import change_point_reports
from ._change_common import (
    fingerprint,
    live_by_name,
    named_values,
    projection_name,
    projection_node,
    projection_param,
)

__all__ = ["SQLServerTableIndexChangeSuggestionMixin"]

_ALTERNATIVES = (ChangePointFallback.SEPARATE_STATEMENT,)
_ALTERNATIVE_PROSE = (
    "The honest route is a separate statement: create or drop the index "
    "manually with CREATE INDEX / DROP INDEX."
)


def _refuse(
    request: TableIndexChangeRequest, reason: str
) -> TableIndexChangeSuggestion:
    """Refuse with the requested properties reported as unhonoured."""
    full_reason = f"{reason} {_ALTERNATIVE_PROSE}"
    return TableIndexChangeSuggestion(
        SuggestionAnswerStatus.REFUSED,
        SuggestionValueState.ABSENT,
        alternatives=_ALTERNATIVES,
        reason=full_reason,
        property_reports=change_point_reports(
            request.requested,
            (),
            {property_: reason for property_ in request.requested},
        ),
    )



#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_TABLE_INDEX_CHANGE_REQUEST = TableIndexChangeRequest()

class SQLServerTableIndexChangeSuggestionMixin:
    """Suggest one standalone CREATE/DROP INDEX statement per changed index."""

    def suggest_table_index_change(
        self, request: TableIndexChangeRequest = _DEFAULT_TABLE_INDEX_CHANGE_REQUEST
    ) -> TableIndexChangeSuggestion:
        """Drop removed indexes, then create the new ones, one per statement."""
        old = named_values(request.old_indexes)
        new = named_values(request.new_indexes)
        if old is None or new is None:
            return _refuse(
                request,
                "CREATE INDEX / DROP INDEX need an index name, and this request "
                "carries a declaration without a usable name.",
            )
        old_live = live_by_name(request.old_index_declarations, IndexDefinition)
        new_live = live_by_name(request.new_index_declarations, IndexDefinition)
        removed = [
            name
            for name, value in old.items()
            if name not in new
            or fingerprint(name, value, old_live) != fingerprint(name, new[name], new_live)
        ]
        added = [
            name
            for name, value in new.items()
            if name not in old
            or fingerprint(name, value, new_live) != fingerprint(name, old[name], old_live)
        ]
        if not removed and not added:
            return TableIndexChangeSuggestion(
                SuggestionAnswerStatus.SATISFIED,
                SuggestionValueState.ABSENT,
                reason="no index changed",
                property_reports=change_point_reports(
                    request.requested, request.requested
                ),
            )

        table_name = request.table_name
        if not isinstance(table_name, str) or not table_name.strip():
            return _refuse(
                request,
                "CREATE INDEX / DROP INDEX need a target table name, and this "
                "request carries none.",
            )

        table = Table(self, table_name)
        statements: List[BaseExpression] = []
        for name in removed:
            statements.append(DropIndexStatement(self, Index(self, name), table))
        for name in added:
            declaration = new_live.get(name, new[name])
            statement = self._create_index(declaration, table)
            if statement is None:
                return _refuse(
                    request,
                    "This index declaration carries a value the generic CREATE "
                    "INDEX statement cannot rebuild (BUCKET_COUNT, an opaque "
                    "predicate, IF NOT EXISTS or CONCURRENTLY); inventing SQL for "
                    "it would be worse than refusing.",
                )
            statements.append(statement)
        return TableIndexChangeSuggestion(
            SuggestionAnswerStatus.SATISFIED,
            SuggestionValueState.VALUED,
            operations=tuple(statements),
            property_reports=change_point_reports(request.requested, request.requested),
        )

    def _create_index(self, projection_value: Any, table: Table) -> Optional[CreateIndexStatement]:
        """Rebuild a CREATE INDEX from a projection or live node, or refuse."""
        name = projection_name(projection_value)
        columns = projection_param(projection_value, "columns")
        if name is None:
            return None
        if (
            not isinstance(columns, (list, tuple))
            or not columns
            or any(not isinstance(column, str) or not column.strip() for column in columns)
        ):
            return None

        # SQL Server has neither CREATE INDEX IF NOT EXISTS nor CONCURRENTLY.
        if projection_param(projection_value, "if_not_exists") or projection_param(
            projection_value, "concurrent"
        ):
            return None
        # A memory-optimized HASH index needs WITH (BUCKET_COUNT = ...), which
        # the generic CreateIndexStatement has no field for.
        if (
            projection_param(projection_value, "hash_index")
            or projection_param(projection_value, "bucket_count") is not None
        ):
            return None

        where = None
        if projection_param(projection_value, "partial_condition") is not None:
            node = projection_node(projection_value)
            where = node.partial_condition if isinstance(node, IndexDefinition) else None
            if not isinstance(where, BaseExpression):
                # A frozen partial condition is an opaque repr; guessing a
                # predicate node would be inventing SQL.
                return None

        include = projection_param(projection_value, "include_columns")
        if include is not None and (
            not isinstance(include, (list, tuple))
            or any(not isinstance(column, str) or not column.strip() for column in include)
        ):
            return None
        index_type = projection_param(projection_value, "type")
        if index_type is not None and not isinstance(index_type, str):
            return None

        return CreateIndexStatement(
            self,
            Index(self, name),
            table,
            list(columns),
            unique=bool(projection_param(projection_value, "unique", False)),
            index_type=index_type,
            where=where,
            include=list(include) if include else None,
        )
