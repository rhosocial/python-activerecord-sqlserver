# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/alter_column_suggestion.py
"""SQL Server's per-operation column ALTER suggestions.

Five intents -- add, drop, rename, modify, reorder -- each with its own request
and value.  T-SQL spells them as:

* add / drop -- ``ALTER TABLE <t> ADD <column>`` / ``DROP COLUMN <column>``
  (``IF EXISTS`` is available from SQL Server 2016);
* rename -- ``EXEC sp_rename N'<schema>.<table>.<column>', N'<new>', N'COLUMN'``
  (there is no ``RENAME COLUMN`` clause);
* modify -- ``ALTER TABLE <t> ALTER COLUMN <column> <type> [NULL | NOT NULL]``,
  which can respell the type and nullability only;
* reorder -- no in-place clause at all, so the answer is a refusal pointing at
  a rebuild.

``ADD COLUMN IF NOT EXISTS`` does not exist in T-SQL; a request that asks for it
is refused rather than formatted without it.
"""

from __future__ import annotations

from ....expression.statements import (
    AddColumnAction,
    AlterTableStatement,
    ColumnAlterOperation,
    DropColumnAction,
)
from ....suggestion import (
    AlterAddColumnRequest,
    AlterAddColumnSuggestion,
    AlterDropColumnRequest,
    AlterDropColumnSuggestion,
    AlterModifyColumnRequest,
    AlterModifyColumnSuggestion,
    AlterRenameColumnRequest,
    AlterRenameColumnSuggestion,
    AlterReorderColumnRequest,
    AlterReorderColumnSuggestion,
    AlterStep,
    AlterStepRole,
    ChangePointFallback,
)
from ..expression.operators.alter_column import SQLServerAlterColumn
from ..expression.statements.rename import SQLServerRenameObjectStatement
from ._alter_common import SQLServerAlterSuggestionBase

__all__ = ["SQLServerAlterColumnSuggestionMixin"]


class SQLServerAlterColumnSuggestionMixin(SQLServerAlterSuggestionBase):
    """Answer the five column ALTER intents with T-SQL's own mechanisms."""

    def suggest_alter_add_column(self, request: AlterAddColumnRequest) -> AlterAddColumnSuggestion:
        """Add one column, or refuse the facts T-SQL's ADD cannot carry."""
        value_class = AlterAddColumnSuggestion
        table, refusal = self._table(request, value_class)
        if refusal is not None:
            return refusal
        if request.declaration is None:
            return self._refused(
                request,
                value_class,
                "ADD COLUMN needs the column declaration to render",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        if request.position is not None:
            return self._refused(
                request,
                value_class,
                "SQL Server's ALTER TABLE ADD has no column-position clause; "
                "a positioned column requires rebuilding the table in the target order",
                fallbacks=(ChangePointFallback.REBUILD,),
            )
        if request.if_not_exists and not self.supports_add_column_if_not_exists():
            return self._refused(
                request,
                value_class,
                "SQL Server has no ADD COLUMN IF NOT EXISTS; pre-check the column "
                "catalogue or drop the column first",
                fallbacks=(ChangePointFallback.OTHER_CLAUSE,),
            )
        declaration = request.declaration
        step = AlterStep(
            AlterStepRole.ADD_COLUMN,
            AlterTableStatement(
                self,
                table,
                AddColumnAction(
                    self,
                    declaration,
                    if_not_exists=request.if_not_exists or None,
                ),
            ),
            target=declaration.name,
        )
        return self._valued(
            request,
            value_class,
            (step,),
            honoured=tuple(str(item) for item in request.requested if str(item) != "order"),
            reasons={
                "order": "SQL Server appends a new column at the end; it has no position clause"
            },
        )

    def suggest_alter_drop_column(
        self, request: AlterDropColumnRequest
    ) -> AlterDropColumnSuggestion:
        """Drop one column, with ``IF EXISTS`` only where the server has it."""
        value_class = AlterDropColumnSuggestion
        table, refusal = self._table(request, value_class)
        if refusal is not None:
            return refusal
        if request.if_exists and not self.supports_drop_column_if_exists():
            return self._refused(
                request,
                value_class,
                "DROP COLUMN IF EXISTS requires SQL Server 2016+; "
                "drop the plain column after checking it exists",
                fallbacks=(ChangePointFallback.OTHER_CLAUSE,),
            )
        step = AlterStep(
            AlterStepRole.DROP_COLUMN,
            AlterTableStatement(
                self,
                table,
                DropColumnAction(self, request.name, if_exists=request.if_exists or None),
            ),
            target=request.name,
        )
        return self._valued(request, value_class, (step,))

    def suggest_alter_rename_column(
        self, request: AlterRenameColumnRequest
    ) -> AlterRenameColumnSuggestion:
        """Rename one column through ``sp_rename``."""
        value_class = AlterRenameColumnSuggestion
        table, refusal = self._table(request, value_class)
        if refusal is not None:
            return refusal
        step = AlterStep(
            AlterStepRole.RENAME_COLUMN,
            SQLServerRenameObjectStatement(
                self,
                f"{table.schema_name or 'dbo'}.{table.name}.{request.name}",
                request.new_name,
                "COLUMN",
            ),
            target=request.new_name,
        )
        return self._valued(request, value_class, (step,))

    def suggest_alter_modify_column(
        self, request: AlterModifyColumnRequest
    ) -> AlterModifyColumnSuggestion:
        """Respell a column's type and nullability, or refuse what ALTER COLUMN cannot."""
        value_class = AlterModifyColumnSuggestion
        table, refusal = self._table(request, value_class)
        if refusal is not None:
            return refusal
        reason, type_changed, nullability_changed, nullable = self._alter_facts(
            request.old_declaration, request.new_declaration
        )
        if reason is not None:
            return self._refused(
                request,
                value_class,
                reason,
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        if not (type_changed or nullability_changed):
            return self._no_action(
                request,
                value_class,
                "the declarations agree on every fact ALTER COLUMN can respell; "
                "a comment change has its own operation",
            )
        declaration = request.new_declaration
        step = AlterStep(
            AlterStepRole.MODIFY_COLUMN,
            AlterTableStatement(
                self,
                table,
                SQLServerAlterColumn(
                    self,
                    request.name,
                    operation=ColumnAlterOperation.SET_DATA_TYPE,
                    data_type=declaration.data_type,
                    nullable=nullability_changed and nullable,
                    not_null=nullability_changed and not nullable,
                ),
            ),
            target=request.name,
        )
        return self._valued(
            request,
            value_class,
            (step,),
            requires_data=bool(request.needs_backfill or request.data_change),
        )

    def suggest_alter_reorder_column(
        self, request: AlterReorderColumnRequest
    ) -> AlterReorderColumnSuggestion:
        """Refuse a reorder: T-SQL has no column-position clause."""
        value_class = AlterReorderColumnSuggestion
        _, refusal = self._table(request, value_class)
        if refusal is not None:
            return refusal
        return self._refused(
            request,
            value_class,
            "SQL Server has no ALTER TABLE column-position clause; a reorder "
            "requires rebuilding the table with the target order",
            fallbacks=(ChangePointFallback.REBUILD,),
        )
