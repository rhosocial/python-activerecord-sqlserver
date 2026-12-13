# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/alter_index_suggestion.py
"""SQL Server's per-operation index ALTER suggestions.

An index change is a standalone statement on SQL Server, not an ``ALTER TABLE``
action: ``CREATE INDEX <name> ON <table> (...)` and ``DROP INDEX <name> ON
<table>`` (``IF EXISTS`` from SQL Server 2016).  A request that carries only
names cannot rebuild an index, so a rename is refused with the declaration it
would need.
"""

from __future__ import annotations

from ....expression.objects import Index
from ....expression.statements import DropIndexStatement
from ....suggestion import (
    AlterAddIndexRequest,
    AlterAddIndexSuggestion,
    AlterDropIndexRequest,
    AlterDropIndexSuggestion,
    AlterRenameIndexRequest,
    AlterRenameIndexSuggestion,
    AlterStep,
    AlterStepRole,
    ChangePointFallback,
    IndexShape,
    create_index_statements,
)
from ._alter_common import SQLServerAlterSuggestionBase

__all__ = ["SQLServerAlterIndexSuggestionMixin"]


class SQLServerAlterIndexSuggestionMixin(SQLServerAlterSuggestionBase):
    """Answer the index ALTER intents with standalone index statements."""

    def suggest_alter_add_index(self, request: AlterAddIndexRequest) -> AlterAddIndexSuggestion:
        """Create one index from its declaration."""
        value_class = AlterAddIndexSuggestion
        table, refusal = self._table(request, value_class)
        if refusal is not None:
            return refusal
        if not self.supports_create_index():
            return self._refused(
                request,
                value_class,
                "this SQL Server configuration cannot create indexes",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        declaration = request.declaration
        if declaration is None:
            return self._refused(
                request,
                value_class,
                "ADD INDEX needs the index declaration to render",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        shape = IndexShape(name=declaration.name, declaration=declaration)
        built = create_index_statements(self, table, (shape,))
        if not built:
            return self._refused(
                request,
                value_class,
                "the index declaration carries no renderable CREATE INDEX",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        step = AlterStep(AlterStepRole.ADD_INDEX, built[0], target=declaration.name)
        return self._valued(request, value_class, (step,))

    def suggest_alter_drop_index(self, request: AlterDropIndexRequest) -> AlterDropIndexSuggestion:
        """Drop one index by name, with ``IF EXISTS`` only where the server has it."""
        value_class = AlterDropIndexSuggestion
        table, refusal = self._table(request, value_class)
        if refusal is not None:
            return refusal
        if not self.supports_drop_index():
            return self._refused(
                request,
                value_class,
                "this SQL Server configuration cannot drop indexes",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        if request.if_exists and not self.supports_index_if_exists():
            return self._refused(
                request,
                value_class,
                "DROP INDEX IF EXISTS requires SQL Server 2016+; "
                "drop the plain index after checking it exists",
                fallbacks=(ChangePointFallback.OTHER_CLAUSE,),
            )
        step = AlterStep(
            AlterStepRole.DROP_INDEX,
            DropIndexStatement(
                self,
                index=Index(self, request.name),
                table=table,
                if_exists=request.if_exists,
            ),
            target=request.name,
        )
        return self._valued(request, value_class, (step,))

    def suggest_alter_rename_index(
        self, request: AlterRenameIndexRequest
    ) -> AlterRenameIndexSuggestion:
        """Refuse a rename: the request carries no declaration to rebuild the index."""
        value_class = AlterRenameIndexSuggestion
        _, refusal = self._table(request, value_class)
        if refusal is not None:
            return refusal
        return self._refused(
            request,
            value_class,
            "renaming an index needs the index declaration to recreate it; the "
            "request carries only the old and new names",
            fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
        )
