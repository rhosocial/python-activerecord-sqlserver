# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/upsert_suggestion.py
"""SQL Server's answer to what an INSERT does when the row already exists.

T-SQL has no conflict clause on the INSERT statement. The intent is expressed
by a separate MERGE statement, so every table request is refused and pointed at
that other statement form; the reason says which one. Answering satisfied here
would let the caller render a clause the grammar does not have.

A view is refused for its own reason: a view is not assumed writable. The
refusal is a value, never an exception -- the model layer raises from the
answer.
"""

from ....suggestion import (
    ObjectKind,
    SuggestionAnswerStatus,
    UpsertFallback,
    UpsertRequest,
    UpsertSuggestion,
)

_NOT_WRITABLE = UpsertSuggestion(
    status=SuggestionAnswerStatus.REFUSED,
    alternatives=(UpsertFallback.WRITABLE_OBJECT,),
    reason="a view is not assumed writable",
)

_MERGE = UpsertSuggestion(
    status=SuggestionAnswerStatus.REFUSED,
    alternatives=(UpsertFallback.OTHER_STATEMENT,),
    reason="upsert here is MERGE, a separate statement, not an INSERT conflict clause",
)


class SQLServerUpsertSuggestionMixin:
    """Refuse the INSERT conflict clause and point at MERGE instead."""

    def suggest_upsert(self, request: UpsertRequest) -> UpsertSuggestion:
        if request.object_kind is ObjectKind.VIEW:
            return _NOT_WRITABLE
        return _MERGE


__all__ = ["SQLServerUpsertSuggestionMixin"]
