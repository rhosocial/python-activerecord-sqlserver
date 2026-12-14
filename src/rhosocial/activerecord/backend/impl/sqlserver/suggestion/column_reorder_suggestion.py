# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/column_reorder_suggestion.py
"""SQL Server's column-reorder suggestion: an explicit refusal.

T-SQL's disk-based ``ALTER TABLE`` grammar has no column-position clause.
``ALTER COLUMN`` changes a column's type, nullability, collation, masking or
sparseness only; ``ADD`` appends the new column *after all existing columns*
(Microsoft Learn, ``ALTER TABLE (Transact-SQL)``, Arguments / ADD: "New columns
are added after all existing columns in the table being altered"). There is no
``FIRST`` / ``AFTER`` / ``POSITION`` form to target, so a reorder point has no
one-action statement chain this protocol can return.

A table rebuild could change the ordinal, but it moves every row and is exactly
the kind of data-affecting multi-step strategy a suggestion must not disguise
as a simple action. A column-reorder point with a difference therefore answers
``refused`` with the rebuild alternative; a point whose old and new orders agree
answers ``satisfied/absent`` -- no change is not a refusal.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    ChangePointFallback,
    ColumnReorderRequest,
    ColumnReorderSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
)
from rhosocial.activerecord.backend.suggestion.definitions.change_plan import (
    change_point_reports,
)

__all__ = ["SQLServerColumnReorderSuggestionMixin"]

_REASON = (
    "SQL Server's disk-based ALTER TABLE has no column-position clause: ADD "
    "appends a column after all existing columns and ALTER COLUMN cannot move "
    "one. Only a table rebuild can change a column's ordinal, so rebuild the "
    "table with the desired column order."
)
_ALTERNATIVES = (ChangePointFallback.REBUILD,)



#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_COLUMN_REORDER_REQUEST = ColumnReorderRequest()

class SQLServerColumnReorderSuggestionMixin:
    """Answer SQL Server's lack of a column-position clause with a refusal."""

    def suggest_column_reorder(
        self, request: ColumnReorderRequest = _DEFAULT_COLUMN_REORDER_REQUEST
    ) -> ColumnReorderSuggestion:
        """No native column-position clause: no change is absent, a change is refused.

        The request's ``old_order`` / ``new_order`` and ``reordered_columns``
        decide whether anything changed at all. Beyond that they are not
        inspected: SQL Server offers no grammar to express the reorder, so the
        refusal is the same for every reorder and names the rebuild a caller
        would need instead.
        """
        unchanged = request.old_order == request.new_order and not request.reordered_columns
        if unchanged:
            return ColumnReorderSuggestion(
                SuggestionAnswerStatus.SATISFIED,
                SuggestionValueState.ABSENT,
                reason="the column order is unchanged",
                property_reports=change_point_reports(
                    request.requested, request.requested
                ),
            )
        return ColumnReorderSuggestion(
            SuggestionAnswerStatus.REFUSED,
            SuggestionValueState.ABSENT,
            alternatives=_ALTERNATIVES,
            reason=_REASON,
            property_reports=change_point_reports(
                request.requested,
                (),
                {property_: _REASON for property_ in request.requested},
            ),
        )
