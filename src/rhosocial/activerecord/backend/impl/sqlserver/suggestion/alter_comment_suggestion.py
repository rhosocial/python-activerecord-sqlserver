# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/alter_comment_suggestion.py
"""SQL Server's comment ALTER suggestion.

SQL Server has no ``COMMENT ON`` statement: a table or column comment is the
``MS_Description`` extended property, written with ``sys.sp_addextendedproperty``
/ ``sp_updateextendedproperty`` / ``sp_dropextendedproperty``.  The operation
(ADD, UPDATE or DROP) follows the request's change verb and the facts it
carries; a change that states neither new text nor an explicit clear is refused
because the procedure needs a value to write.
"""

from __future__ import annotations

from ....suggestion import (
    AlterCommentRequest,
    AlterCommentSuggestion,
    AlterStep,
    AlterStepRole,
    ChangePointFallback,
    TableObjectOperation,
)
from ..expression.statements.extended_property import (
    SQLServerExtendedPropertyWriteStatement,
)
from ._alter_common import SQLServerAlterSuggestionBase

__all__ = ["SQLServerAlterCommentSuggestionMixin"]


class SQLServerAlterCommentSuggestionMixin(SQLServerAlterSuggestionBase):
    """Answer a comment change with the extended-property procedure call."""

    def suggest_alter_comment(self, request: AlterCommentRequest) -> AlterCommentSuggestion:
        """Add, update or drop one ``MS_Description`` extended property."""
        value_class = AlterCommentSuggestion
        table, refusal = self._table(request, value_class)
        if refusal is not None:
            return refusal
        if request.clear or request.change is TableObjectOperation.DROP:
            operation = "DROP"
            value = None
        elif request.new_text is None:
            return self._refused(
                request,
                value_class,
                "a comment change needs the new text or an explicit clear",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        elif request.change is TableObjectOperation.CREATE or request.old_text is None:
            operation = "ADD"
            value = request.new_text
        else:
            operation = "UPDATE"
            value = request.new_text
        statement = SQLServerExtendedPropertyWriteStatement(
            self,
            operation,
            "MS_Description",
            value=value,
            level0type="SCHEMA",
            level0name=table.schema_name or "dbo",
            level1type="TABLE",
            level1name=table.name,
            level2type="COLUMN" if request.column else None,
            level2name=request.column,
        )
        step = AlterStep(AlterStepRole.COMMENT, statement, target=request.column or "table")
        return self._valued(request, value_class, (step,))
