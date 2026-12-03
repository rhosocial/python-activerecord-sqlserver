# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/dml_returning_suggestion.py
"""SQL Server's answer to how a write hands the affected rows back.

T-SQL returns the affected rows through an ``OUTPUT`` clause, a result set the
client reads back; it has no ``RETURNING`` result set and no single-value
identity function. ``supports_returning_into()`` being true means the rows may
be redirected ``INTO`` a table, a placement choice inside the same OUTPUT
mechanism -- it does not make OUTPUT a bound ``RETURNING INTO`` call. The
suggestion therefore names ``OUTPUT`` for every writable table, regardless of
that probe.

The answer is operation-aware: INSERT, UPDATE and DELETE each consult their
own OUTPUT capability and return OUTPUT when it is available. If it is not,
the fallback is a follow-up read whose timing differs by operation. INSERT and
UPDATE read after the write, by the primary key or (for UPDATE) the write
predicate; DELETE must read BEFORE the write, because the deleted row no longer
exists afterwards.

There is no dialect-level ``last_insert_id``: an IDENTITY value comes back as a
column of the OUTPUT result set, not as a statement-level scalar.

A follow-up read needs a consistency guarantee too: after a write the same
session is enough to see the engine's own write, while a pre-DELETE read must
run in the same explicit transaction as the write it precedes.
"""

from __future__ import annotations

from typing import Optional

from ....suggestion import (
    DMLOperation,
    DMLReturningRequest,
    DMLReturningSuggestion,
    FollowUpKeySource,
    FollowUpTiming,
    ObjectKind,
    ReturningColumns,
    ReturningConsistency,
    ReturningMechanism,
    ReturningResult,
    ReturningScope,
    ReturningValueType,
    follow_up_read,
)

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


def _follow_up(key_source: FollowUpKeySource, *, timing: FollowUpTiming) -> DMLReturningSuggestion:
    """Read the row back by a known key around the write."""
    consistency = (
        ReturningConsistency.SAME_TRANSACTION
        if timing is FollowUpTiming.BEFORE_WRITE
        else ReturningConsistency.SAME_SESSION
    )
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.FOLLOW_UP,
        result=ReturningResult.ROW,
        columns=ReturningColumns.ANY,
        value_type=ReturningValueType.ANY,
        scope=ReturningScope.SINGLE,
        consistency=consistency,
        follow_up=follow_up_read(key_source, timing=timing, consistency=consistency),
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


def _insert_follow_up_key(
    request: DMLReturningRequest,
) -> Optional[FollowUpKeySource]:
    """The key an INSERT can be read back by, if the caller has one."""
    if request.caller_key:
        return FollowUpKeySource.PRIMARY_KEY
    if request.natural_key:
        return FollowUpKeySource.NATURAL_KEY
    return None


def _update_follow_up_key(request: DMLReturningRequest) -> FollowUpKeySource:
    """UPDATE can always re-read the rows its own predicate selected."""
    if request.caller_key:
        return FollowUpKeySource.PRIMARY_KEY
    return FollowUpKeySource.WRITE_PREDICATE


def _delete_follow_up_key(request: DMLReturningRequest) -> FollowUpKeySource:
    """DELETE can pre-read the rows its own predicate selected."""
    if request.caller_key:
        return FollowUpKeySource.PRIMARY_KEY
    return FollowUpKeySource.WRITE_PREDICATE


class SQLServerDMLReturningSuggestionMixin:
    """Answer with OUTPUT per operation, with a key-based follow-up as fallback."""

    def suggest_dml_returning(self, request: DMLReturningRequest) -> DMLReturningSuggestion:
        """Name the mechanism SQL Server uses to hand affected rows back.

        A view is refused outright. A writable table uses OUTPUT whenever the
        operation's capability allows it; SQL Server has no single-value
        identity mechanism, so the next choice is a follow-up read. INSERT
        needs a caller or natural key to name the new row. UPDATE and DELETE
        can always fall back to the statement's own predicate, reading after
        the UPDATE and before the DELETE.
        """
        if request.object_kind is ObjectKind.VIEW:
            return _not_writable()

        if request.operation is DMLOperation.INSERT:
            if self.supports_returning_insert():
                return _output(request.bulk)
            key_source = _insert_follow_up_key(request)
            if key_source is not None:
                return _follow_up(key_source, timing=FollowUpTiming.AFTER_WRITE)
            return _no_return()

        if request.operation is DMLOperation.UPDATE:
            if self.supports_returning_update():
                return _output(request.bulk)
            return _follow_up(_update_follow_up_key(request), timing=FollowUpTiming.AFTER_WRITE)

        if self.supports_returning_delete():
            return _output(request.bulk)
        return _follow_up(_delete_follow_up_key(request), timing=FollowUpTiming.BEFORE_WRITE)
