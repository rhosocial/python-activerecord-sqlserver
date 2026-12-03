# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/dml_returning_suggestion.py
"""SQL Server's answer to how an INSERT hands the new record back.

T-SQL returns the affected rows through an ``OUTPUT`` clause, a result set the
client reads back; it has no ``RETURNING`` result set and no single-value
identity function. ``supports_returning_into()`` being true means the rows may
be redirected ``INTO`` a table, a placement choice inside the same OUTPUT
mechanism -- it does not make OUTPUT a bound ``RETURNING INTO`` call. The
suggestion therefore names ``OUTPUT`` for every writable table, regardless of
that probe.

There is no dialect-level ``last_insert_id``: an IDENTITY value comes back as a
column of the OUTPUT result set, not as a statement-level scalar. Only if OUTPUT
were unavailable does a follow-up read by a known unique key remain, and even
then the insert and the read must share one transaction. That branch is a
fallback; normal SQL Server always answers ``OUTPUT``.
"""
from __future__ import annotations

from ....suggestion import (
    DMLReturningRequest,
    DMLReturningSuggestion,
    ObjectKind,
    ReturningColumns,
    ReturningConsistency,
    ReturningMechanism,
    ReturningResult,
    ReturningScope,
    ReturningValueType,
)
from ....suggestion.protocols import DMLReturningSuggestionSupport

__all__ = ["SQLServerDMLReturningSuggestionMixin"]


def _not_writable() -> DMLReturningSuggestion:
    """A view is refused before any mechanism is considered."""
    return DMLReturningSuggestion(
        writable=False,
        mechanism=ReturningMechanism.NONE,
        result=ReturningResult.NONE,
        columns=ReturningColumns.NONE,
        value_type=ReturningValueType.NONE,
        scope=ReturningScope.NONE,
        consistency=ReturningConsistency.NONE,
    )


def _output(bulk: bool) -> DMLReturningSuggestion:
    """OUTPUT returns the written rows, one per affected row."""
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.OUTPUT,
        result=ReturningResult.ROW,
        columns=ReturningColumns.ANY,
        value_type=ReturningValueType.ANY,
        scope=ReturningScope.PER_ROW if bulk else ReturningScope.SINGLE,
        consistency=ReturningConsistency.NONE,
    )


def _follow_up() -> DMLReturningSuggestion:
    """Read the row back by a known unique key in the same transaction."""
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.FOLLOW_UP,
        result=ReturningResult.ROW,
        columns=ReturningColumns.ANY,
        value_type=ReturningValueType.ANY,
        scope=ReturningScope.SINGLE,
        consistency=ReturningConsistency.SAME_TRANSACTION,
    )


def _no_return() -> DMLReturningSuggestion:
    """The row is writable, but nothing names it for a read-back."""
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.NONE,
        result=ReturningResult.NONE,
        columns=ReturningColumns.NONE,
        value_type=ReturningValueType.NONE,
        scope=ReturningScope.NONE,
        consistency=ReturningConsistency.NONE,
    )


class SQLServerDMLReturningSuggestionMixin(DMLReturningSuggestionSupport):
    """Answer with OUTPUT, with a key-based follow-up as the only fallback."""

    def suggest_dml_returning(
        self, request: DMLReturningRequest
    ) -> DMLReturningSuggestion:
        """Name the mechanism SQL Server uses to hand the new row back.

        A view is refused outright. A writable table uses OUTPUT whenever the
        statement may carry it; SQL Server has no single-value identity
        mechanism, so the next choice is a follow-up read, and only when a
        unique key is known. Without a key the table is writable but the new
        row cannot be named again.
        """
        if request.object_kind is ObjectKind.VIEW:
            return _not_writable()

        if self.supports_returning_insert():
            return _output(request.bulk)

        if request.natural_key or request.caller_key:
            return _follow_up()

        return _no_return()
