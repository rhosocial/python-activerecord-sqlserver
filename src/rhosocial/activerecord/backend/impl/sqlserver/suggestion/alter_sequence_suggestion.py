# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/alter_sequence_suggestion.py
"""SQL Server's per-operation sequence ALTER suggestions.

SQL Server 2012+ has sequence objects: ``CREATE SEQUENCE``, ``DROP SEQUENCE``
(``IF EXISTS`` from 2016) and ``ALTER SEQUENCE``.  An alter is answered as the
drop + create pair, because the request carries the target name and the
suggestion layer only composes existing statements.
"""

from __future__ import annotations

from ....expression.objects import Sequence
from ....expression.statements import CreateSequenceStatement, DropSequenceStatement
from ....suggestion import (
    AlterAlterSequenceRequest,
    AlterAlterSequenceSuggestion,
    AlterCreateSequenceRequest,
    AlterCreateSequenceSuggestion,
    AlterDropSequenceRequest,
    AlterDropSequenceSuggestion,
    AlterStep,
    AlterStepRole,
    ChangePointFallback,
)
from ._alter_common import SQLServerAlterSuggestionBase

__all__ = ["SQLServerAlterSequenceSuggestionMixin"]


class SQLServerAlterSequenceSuggestionMixin(SQLServerAlterSuggestionBase):
    """Answer the sequence ALTER intents with sequence DDL."""

    def suggest_alter_create_sequence(
        self, request: AlterCreateSequenceRequest
    ) -> AlterCreateSequenceSuggestion:
        """Create one sequence, or refuse when this version has none."""
        value_class = AlterCreateSequenceSuggestion
        _, refusal = self._table(request, value_class)
        if refusal is not None:
            return refusal
        if not self.supports_create_sequence():
            return self._refused(
                request,
                value_class,
                "SEQUENCE objects require SQL Server 2012+",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        if not request.name:
            return self._refused(
                request,
                value_class,
                "CREATE SEQUENCE needs a sequence name",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        step = AlterStep(
            AlterStepRole.SEQUENCE_CREATE,
            CreateSequenceStatement(self, Sequence(self, request.name), owned_by=request.owned_by),
            target=request.name,
        )
        return self._valued(request, value_class, (step,))

    def suggest_alter_drop_sequence(
        self, request: AlterDropSequenceRequest
    ) -> AlterDropSequenceSuggestion:
        """Drop one sequence, with ``IF EXISTS`` only where the server has it."""
        value_class = AlterDropSequenceSuggestion
        _, refusal = self._table(request, value_class)
        if refusal is not None:
            return refusal
        if not self.supports_drop_sequence():
            return self._refused(
                request,
                value_class,
                "SEQUENCE objects require SQL Server 2012+",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        if request.if_exists and not self.supports_sequence_if_exists():
            return self._refused(
                request,
                value_class,
                "DROP SEQUENCE IF EXISTS requires SQL Server 2016+; drop the "
                "plain sequence after checking it exists",
                fallbacks=(ChangePointFallback.OTHER_CLAUSE,),
            )
        step = AlterStep(
            AlterStepRole.SEQUENCE_DROP,
            DropSequenceStatement(self, Sequence(self, request.name), if_exists=request.if_exists),
            target=request.name,
        )
        return self._valued(request, value_class, (step,))

    def suggest_alter_alter_sequence(
        self, request: AlterAlterSequenceRequest
    ) -> AlterAlterSequenceSuggestion:
        """Change a sequence by dropping the old object and creating the target."""
        value_class = AlterAlterSequenceSuggestion
        _, refusal = self._table(request, value_class)
        if refusal is not None:
            return refusal
        if not self.supports_alter_sequence():
            return self._refused(
                request,
                value_class,
                "SEQUENCE objects require SQL Server 2012+",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        target = request.new_name or request.name
        steps = (
            AlterStep(
                AlterStepRole.SEQUENCE_DROP,
                DropSequenceStatement(self, Sequence(self, request.name)),
                target=request.name,
            ),
            AlterStep(
                AlterStepRole.SEQUENCE_CREATE,
                CreateSequenceStatement(self, Sequence(self, target)),
                target=target,
            ),
        )
        return self._valued(request, value_class, steps)
