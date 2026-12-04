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

A follow-up read needs a consistency guarantee too: the write and the read must
share one explicit transaction, so the read observes the version the write
produced. A pre-DELETE read reads BEFORE the write, so it also takes a row lock
(``UPDLOCK``); without it another transaction could replace the row between the
read and the delete. An after-write read needs no lock: the write itself holds
the row until commit.
"""

from __future__ import annotations

from typing import Any, Optional, Tuple

from ....suggestion import (
    DMLOperation,
    DMLReturningRequest,
    DMLReturningSuggestion,
    FollowUpKeySource,
    FollowUpLock,
    FollowUpTiming,
    ObjectKind,
    ReturningColumns,
    ReturningConsistency,
    ReturningMechanism,
    ReturningResult,
    ReturningScope,
    ReturningValueType,
    follow_up_read,
    suggestion_property_reports,
)

__all__ = ["SQLServerDMLReturningSuggestionMixin"]

#: Every property a caller can put in a ``DMLReturningRequest``. Each answer
#: reports all six so a consumer can tell which parts it honoured.
_REQUEST_PROPERTIES = (
    "object_kind",
    "primary_key",
    "natural_key",
    "caller_key",
    "bulk",
    "operation",
)

_VIEW_REASON = (
    "SQL Server does not assume a view is writable; the request names a view, "
    "so no mechanism is chosen."
)
_VIEW_ALTERNATIVES = ("insert into a base table instead of a view",)

_NO_RETURN_REASON = (
    "The operation's OUTPUT capability is unavailable and the INSERT carries no "
    "key the caller holds: no primary-key values (caller_key) and no natural key "
    "identify the new row for a follow-up read."
)
_NO_RETURN_ALTERNATIVES = (
    "set caller_key=True and supply the primary-key values",
    "declare a natural key and set natural_key=True",
)


def _refused_reports(reason: str) -> Tuple[Any, ...]:
    """Report every request property as unhonoured, with one shared reason."""
    return suggestion_property_reports(
        _REQUEST_PROPERTIES, (), {name: reason for name in _REQUEST_PROPERTIES}
    )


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
        alternatives=_VIEW_ALTERNATIVES,
        reason=_VIEW_REASON,
        property_reports=_refused_reports(_VIEW_REASON),
    )


def _output(bulk: bool) -> DMLReturningSuggestion:
    """OUTPUT returns the written rows, one per affected row.

    OUTPUT can return any column and serves every operation, so every request
    property is honoured; ``bulk`` only selects the scope.
    """
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.OUTPUT,
        result=ReturningResult.ROW,
        columns=ReturningColumns.ANY,
        value_type=ReturningValueType.ANY,
        scope=ReturningScope.PER_ROW if bulk else ReturningScope.SINGLE,
        consistency=ReturningConsistency.NONE,
        property_reports=suggestion_property_reports(_REQUEST_PROPERTIES, _REQUEST_PROPERTIES),
    )


def _follow_up(
    request: DMLReturningRequest,
    key_source: FollowUpKeySource,
    *,
    timing: FollowUpTiming,
) -> DMLReturningSuggestion:
    """Read the row back by a known key around the write.

    The read always shares the write's explicit transaction: a weaker guarantee
    cannot promise the row the write produced. A pre-write read locks the row,
    because it must survive the gap before the write; an after-write read does
    not, because the write still holds the row.
    """
    lock = FollowUpLock.ROW if timing is FollowUpTiming.BEFORE_WRITE else FollowUpLock.NONE
    consistency = ReturningConsistency.SAME_TRANSACTION
    honoured = list(_REQUEST_PROPERTIES)
    reasons = {}
    if request.bulk:
        honoured.remove("bulk")
        reasons["bulk"] = (
            "A follow-up read returns one row, not one row per affected row; "
            "the bulk scope is not honoured."
        )
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.FOLLOW_UP,
        result=ReturningResult.ROW,
        columns=ReturningColumns.ANY,
        value_type=ReturningValueType.ANY,
        scope=ReturningScope.SINGLE,
        consistency=consistency,
        follow_up=follow_up_read(key_source, timing=timing, consistency=consistency, lock=lock),
        property_reports=suggestion_property_reports(_REQUEST_PROPERTIES, honoured, reasons),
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
        alternatives=_NO_RETURN_ALTERNATIVES,
        reason=_NO_RETURN_REASON,
        property_reports=_refused_reports(_NO_RETURN_REASON),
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
                return _follow_up(request, key_source, timing=FollowUpTiming.AFTER_WRITE)
            return _no_return()

        if request.operation is DMLOperation.UPDATE:
            if self.supports_returning_update():
                return _output(request.bulk)
            return _follow_up(
                request,
                _update_follow_up_key(request),
                timing=FollowUpTiming.AFTER_WRITE,
            )

        if self.supports_returning_delete():
            return _output(request.bulk)
        return _follow_up(
            request,
            _delete_follow_up_key(request),
            timing=FollowUpTiming.BEFORE_WRITE,
        )
