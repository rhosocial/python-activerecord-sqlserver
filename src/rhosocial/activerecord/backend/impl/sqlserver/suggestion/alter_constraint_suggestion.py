# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/alter_constraint_suggestion.py
"""SQL Server's per-operation constraint and primary-key ALTER suggestions.

T-SQL adds a constraint with ``ALTER TABLE <t> ADD CONSTRAINT ...`` and drops
it by name with ``ALTER TABLE <t> DROP CONSTRAINT <name>`` (``IF EXISTS`` from
SQL Server 2016).  The primary key is a constraint like any other on this
engine -- there is one per table -- so its add/drop are the same statements
addressed through the primary-key operations.

A rename request carries only names; SQL Server cannot rename a constraint
without rebuilding it from a declaration, so that answer is a refusal.
"""

from __future__ import annotations

from ....expression.statements import (
    AddTableConstraintAction,
    AlterTableStatement,
    DropTableConstraintAction,
    TableConstraint,
)
from ....suggestion import (
    AlterAddConstraintRequest,
    AlterAddConstraintSuggestion,
    AlterAddPrimaryKeyRequest,
    AlterAddPrimaryKeySuggestion,
    AlterDropConstraintRequest,
    AlterDropConstraintSuggestion,
    AlterDropPrimaryKeyRequest,
    AlterDropPrimaryKeySuggestion,
    AlterRenameConstraintRequest,
    AlterRenameConstraintSuggestion,
    AlterStep,
    AlterStepRole,
    ChangePointFallback,
)
from ._alter_common import SQLServerAlterSuggestionBase

__all__ = ["SQLServerAlterConstraintSuggestionMixin"]


class SQLServerAlterConstraintSuggestionMixin(SQLServerAlterSuggestionBase):
    """Answer the constraint and primary-key ALTER intents."""

    def _add_constraint(self, request, value_class, declaration):
        """One ``ADD CONSTRAINT`` step, shared by the constraint and PK intents."""
        table, refusal = self._table(request, value_class)
        if refusal is not None:
            return refusal
        if not self.supports_add_constraint():
            return self._refused(
                request,
                value_class,
                "this SQL Server configuration cannot add constraints",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        if not isinstance(declaration, TableConstraint):
            return self._refused(
                request,
                value_class,
                "ADD CONSTRAINT needs the constraint declaration to render",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        step = AlterStep(
            AlterStepRole.ADD_CONSTRAINT,
            AlterTableStatement(self, table, AddTableConstraintAction(self, declaration)),
            target=declaration.name,
        )
        return self._valued(request, value_class, (step,))

    def _drop_constraint(self, request, value_class, name, old_declaration, target):
        """One ``DROP CONSTRAINT`` step, shared by the constraint and PK intents."""
        table, refusal = self._table(request, value_class)
        if refusal is not None:
            return refusal
        if not self.supports_drop_constraint():
            return self._refused(
                request,
                value_class,
                "this SQL Server configuration cannot drop constraints",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        if name is None and old_declaration is None:
            return self._refused(
                request,
                value_class,
                "DROP CONSTRAINT needs the constraint name or its declaration",
                fallbacks=(ChangePointFallback.SUPPLY_FIELD,),
            )
        step = AlterStep(
            AlterStepRole.DROP_CONSTRAINT,
            AlterTableStatement(
                self,
                table,
                DropTableConstraintAction(
                    self,
                    constraint_name=name,
                    constraint=old_declaration,
                ),
            ),
            target=target,
        )
        return self._valued(request, value_class, (step,))

    def suggest_alter_add_constraint(
        self, request: AlterAddConstraintRequest
    ) -> AlterAddConstraintSuggestion:
        """Add one table constraint."""
        return self._add_constraint(request, AlterAddConstraintSuggestion, request.declaration)

    def suggest_alter_drop_constraint(
        self, request: AlterDropConstraintRequest
    ) -> AlterDropConstraintSuggestion:
        """Drop one table constraint by name or declaration."""
        return self._drop_constraint(
            request,
            AlterDropConstraintSuggestion,
            request.name,
            request.old_declaration,
            request.name or "constraint",
        )

    def suggest_alter_rename_constraint(
        self, request: AlterRenameConstraintRequest
    ) -> AlterRenameConstraintSuggestion:
        """Refuse a rename: the request carries no declaration to rebuild it."""
        value_class = AlterRenameConstraintSuggestion
        _, refusal = self._table(request, value_class)
        if refusal is not None:
            return refusal
        return self._refused(
            request,
            value_class,
            "renaming a constraint needs the constraint declaration to recreate "
            "it; the request carries only the old and new names",
            fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
        )

    def suggest_alter_add_primary_key(
        self, request: AlterAddPrimaryKeyRequest
    ) -> AlterAddPrimaryKeySuggestion:
        """Add the table's primary key as a constraint."""
        value_class = AlterAddPrimaryKeySuggestion
        if not self.supports_primary_key_constraint():
            table, refusal = self._table(request, value_class)
            if refusal is not None:
                return refusal
            return self._refused(
                request,
                value_class,
                "this SQL Server configuration cannot declare a primary key",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        return self._add_constraint(request, value_class, request.declaration)

    def suggest_alter_drop_primary_key(
        self, request: AlterDropPrimaryKeyRequest
    ) -> AlterDropPrimaryKeySuggestion:
        """Drop the table's primary key by name or declaration."""
        return self._drop_constraint(
            request,
            AlterDropPrimaryKeySuggestion,
            request.name,
            request.old_declaration,
            request.name or "primary_key",
        )
