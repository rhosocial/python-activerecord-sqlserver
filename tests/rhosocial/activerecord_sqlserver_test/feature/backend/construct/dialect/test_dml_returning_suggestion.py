# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/dialect/test_dml_returning_suggestion.py
"""Offline contract tests for SQL Server's DML-returning suggestion.

No server is needed: the suggestion is a pure value. These tests pin the
operation-aware OUTPUT answer, the view refusal, the follow-up fallback that
only applies when the matching OUTPUT capability is unavailable, the timing,
lock and key source of that follow-up recipe, and the module that owns the
implementation.
"""

import dataclasses

import pytest

from rhosocial.activerecord.backend.impl.sqlserver.backend.backend import (
    SQLServerUnicodeDialect,
)
from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect
from rhosocial.activerecord.backend.suggestion import (
    DMLOperation,
    DMLReturningRequest,
    DMLReturningSuggestion,
    FollowUpKeySource,
    FollowUpLock,
    FollowUpTiming,
    ObjectKind,
    PrimaryKeyShape,
    ReturningColumns,
    ReturningConsistency,
    ReturningMechanism,
    ReturningResult,
    ReturningScope,
    ReturningValueType,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    DMLReturningSuggestionSupport,
)

_SUGGESTION_PACKAGE = "rhosocial.activerecord.backend.impl.sqlserver.suggestion"

INTEGER_KEY = PrimaryKeyShape(columns=("id",), integer=True, database_generated=True)
STRING_KEY = PrimaryKeyShape(columns=("code",), integer=False, database_generated=False)
COMPOSITE_KEY = PrimaryKeyShape(columns=("tenant_id", "id"), integer=True, database_generated=False)

ALL_OPERATIONS = (DMLOperation.INSERT, DMLOperation.UPDATE, DMLOperation.DELETE)

pytestmark = [pytest.mark.feature, pytest.mark.backend]


@pytest.fixture
def dialect():
    return SQLServerDialect(version=(16, 0, 0))


def _table(
    pk=INTEGER_KEY,
    *,
    bulk=False,
    natural_key=False,
    caller_key=False,
    operation=DMLOperation.INSERT,
):
    return DMLReturningRequest(
        object_kind=ObjectKind.TABLE,
        primary_key=pk,
        natural_key=natural_key,
        caller_key=caller_key,
        bulk=bulk,
        operation=operation,
    )


def _hide_output(dialect, monkeypatch, operation):
    """Pretend the OUTPUT capability is unavailable for one operation."""
    probe = {
        DMLOperation.INSERT: "supports_returning_insert",
        DMLOperation.UPDATE: "supports_returning_update",
        DMLOperation.DELETE: "supports_returning_delete",
    }[operation]
    monkeypatch.setattr(dialect, probe, lambda: False)


class TestProtocolRegistration:
    def test_both_dialects_satisfy_the_protocol(self, dialect):
        unicode_dialect = SQLServerUnicodeDialect((16, 0, 0))
        assert isinstance(dialect, DMLReturningSuggestionSupport)
        assert isinstance(unicode_dialect, DMLReturningSuggestionSupport)
        assert callable(dialect.suggest_dml_returning)
        assert callable(unicode_dialect.suggest_dml_returning)

    def test_implementation_lives_in_the_suggestion_package(self, dialect):
        method = dialect.suggest_dml_returning
        owner = type(dialect).suggest_dml_returning
        assert owner.__module__.startswith(_SUGGESTION_PACKAGE + ".")
        assert owner.__module__.endswith("dml_returning_suggestion")
        assert method.__func__.__module__ == owner.__module__

    def test_answer_is_a_frozen_suggestion(self, dialect):
        answer = dialect.suggest_dml_returning(_table())
        assert isinstance(answer, DMLReturningSuggestion)
        assert dataclasses.is_dataclass(answer)
        with pytest.raises(dataclasses.FrozenInstanceError):
            answer.mechanism = ReturningMechanism.NONE


class TestView:
    def test_view_is_not_writable(self, dialect):
        answer = dialect.suggest_dml_returning(
            DMLReturningRequest(object_kind=ObjectKind.VIEW, primary_key=INTEGER_KEY)
        )
        assert answer.writable is False
        assert answer.mechanism is ReturningMechanism.NONE
        assert answer.result is ReturningResult.NONE
        assert answer.columns is ReturningColumns.NONE
        assert answer.value_type is ReturningValueType.NONE
        assert answer.scope is ReturningScope.NONE
        assert answer.consistency is ReturningConsistency.NONE
        assert answer.follow_up is None

    def test_view_refusal_does_not_depend_on_operation_or_key_shape(self, dialect):
        for operation in ALL_OPERATIONS:
            for pk in (INTEGER_KEY, STRING_KEY, COMPOSITE_KEY, None):
                for bulk in (False, True):
                    answer = dialect.suggest_dml_returning(
                        DMLReturningRequest(
                            object_kind=ObjectKind.VIEW,
                            primary_key=pk,
                            natural_key=True,
                            caller_key=True,
                            bulk=bulk,
                            operation=operation,
                        )
                    )
                    assert answer.writable is False
                    assert answer.mechanism is ReturningMechanism.NONE
                    assert answer.follow_up is None


class TestImmediateOutput:
    @pytest.mark.parametrize("operation", ALL_OPERATIONS)
    def test_single_row_uses_output(self, dialect, operation):
        answer = dialect.suggest_dml_returning(_table(operation=operation))
        assert answer.writable is True
        assert answer.mechanism is ReturningMechanism.OUTPUT
        assert answer.result is ReturningResult.ROW
        assert answer.columns is ReturningColumns.ANY
        assert answer.value_type is ReturningValueType.ANY
        assert answer.scope is ReturningScope.SINGLE
        assert answer.consistency is ReturningConsistency.NONE
        assert answer.follow_up is None

    @pytest.mark.parametrize("operation", ALL_OPERATIONS)
    def test_bulk_returns_per_row(self, dialect, operation):
        answer = dialect.suggest_dml_returning(_table(bulk=True, operation=operation))
        assert answer.mechanism is ReturningMechanism.OUTPUT
        assert answer.scope is ReturningScope.PER_ROW
        assert answer.follow_up is None

    @pytest.mark.parametrize("operation", ALL_OPERATIONS)
    def test_matching_probe_gates_each_operation(self, dialect, operation):
        answer = dialect.suggest_dml_returning(_table(operation=operation))
        assert answer.mechanism is ReturningMechanism.OUTPUT
        assert answer.mechanism.is_immediate is True

    def test_output_is_not_returning_into_despite_the_probe(self, dialect):
        # ``supports_returning_into`` describes a placement option inside
        # OUTPUT; it must not be read as a bound RETURNING INTO mechanism.
        assert dialect.supports_returning_into() is True
        for operation in ALL_OPERATIONS:
            answer = dialect.suggest_dml_returning(_table(operation=operation))
            assert answer.mechanism is ReturningMechanism.OUTPUT
            assert answer.mechanism is not ReturningMechanism.RETURNING_INTO

    @pytest.mark.parametrize(
        "pk",
        (INTEGER_KEY, STRING_KEY, COMPOSITE_KEY, None),
        ids=("integer", "string", "composite", "keyless"),
    )
    def test_every_primary_key_shape_still_uses_output(self, dialect, pk):
        for operation in ALL_OPERATIONS:
            for bulk in (False, True):
                answer = dialect.suggest_dml_returning(_table(pk, bulk=bulk, operation=operation))
                assert answer.writable is True
                assert answer.mechanism is ReturningMechanism.OUTPUT
                assert answer.result is ReturningResult.ROW
                assert answer.columns is ReturningColumns.ANY
                assert answer.value_type is ReturningValueType.ANY
                assert answer.scope is (ReturningScope.PER_ROW if bulk else ReturningScope.SINGLE)
                assert answer.follow_up is None

    @pytest.mark.parametrize(
        "pk",
        (INTEGER_KEY, STRING_KEY, COMPOSITE_KEY, None),
        ids=("integer", "string", "composite", "keyless"),
    )
    def test_no_shape_ever_selects_last_insert_id(self, dialect, pk):
        for operation in ALL_OPERATIONS:
            for bulk in (False, True):
                for natural_key in (False, True):
                    answer = dialect.suggest_dml_returning(
                        _table(
                            pk,
                            bulk=bulk,
                            natural_key=natural_key,
                            operation=operation,
                        )
                    )
                    assert answer.mechanism is not ReturningMechanism.LAST_INSERT_ID
                    assert answer.result is not ReturningResult.SCALAR
                    assert answer.value_type is not ReturningValueType.INTEGER


class TestPropertyReports:
    """Every answer covers all six request properties."""

    REQUEST = ("object_kind", "primary_key", "natural_key", "caller_key", "bulk", "operation")

    def _names(self, answer):
        return tuple(report.name for report in answer.property_reports)

    def _assert_covers(self, answer):
        assert self._names(answer) == self.REQUEST
        for report in answer.property_reports:
            assert isinstance(report.honoured, bool)

    @pytest.mark.parametrize("operation", ALL_OPERATIONS)
    def test_output_reports_every_property_as_honoured(self, dialect, operation):
        for bulk in (False, True):
            answer = dialect.suggest_dml_returning(_table(bulk=bulk, operation=operation))
            self._assert_covers(answer)
            assert all(report.honoured for report in answer.property_reports)

    def test_follow_up_covers_all_six_and_names_the_bulk_limit(self, dialect, monkeypatch):
        for operation in ALL_OPERATIONS:
            _hide_output(dialect, monkeypatch, operation)
            answer = dialect.suggest_dml_returning(
                _table(caller_key=True, bulk=True, operation=operation)
            )
            assert answer.mechanism is ReturningMechanism.FOLLOW_UP
            self._assert_covers(answer)
            bulk = next(r for r in answer.property_reports if r.name == "bulk")
            assert bulk.honoured is False
            assert bulk.reason
            assert all(
                report.honoured
                for report in answer.property_reports
                if report.name != "bulk"
            )

    def test_non_bulk_follow_up_honours_every_property(self, dialect, monkeypatch):
        for operation in ALL_OPERATIONS:
            _hide_output(dialect, monkeypatch, operation)
            answer = dialect.suggest_dml_returning(_table(caller_key=True, operation=operation))
            self._assert_covers(answer)
            assert all(report.honoured for report in answer.property_reports)

    def test_view_refusal_reports_nothing_honoured_with_a_reason(self, dialect):
        answer = dialect.suggest_dml_returning(
            DMLReturningRequest(object_kind=ObjectKind.VIEW, primary_key=INTEGER_KEY)
        )
        assert answer.mechanism is ReturningMechanism.NONE
        self._assert_covers(answer)
        assert all(report.honoured is False for report in answer.property_reports)
        assert all(report.reason for report in answer.property_reports)
        assert answer.reason and answer.alternatives

    def test_no_return_names_a_reason_and_the_keys_it_would_need(self, dialect, monkeypatch):
        _hide_output(dialect, monkeypatch, DMLOperation.INSERT)
        answer = dialect.suggest_dml_returning(_table(None))
        assert answer.writable is True
        assert answer.mechanism is ReturningMechanism.NONE
        assert answer.state == "absent"
        self._assert_covers(answer)
        assert all(report.honoured is False for report in answer.property_reports)
        assert all(report.reason for report in answer.property_reports)
        assert answer.reason
        assert answer.alternatives
        assert any("caller_key" in item for item in answer.alternatives)
        assert any("natural_key" in item for item in answer.alternatives)


class TestInsertFollowUp:
    """INSERT without OUTPUT can only re-read by a key the caller holds."""

    def test_caller_key_reads_after_the_write_by_the_primary_key(self, dialect, monkeypatch):
        _hide_output(dialect, monkeypatch, DMLOperation.INSERT)
        answer = dialect.suggest_dml_returning(_table(COMPOSITE_KEY, caller_key=True))
        assert answer.mechanism is ReturningMechanism.FOLLOW_UP
        assert answer.scope is ReturningScope.SINGLE
        assert answer.consistency is ReturningConsistency.SAME_TRANSACTION
        assert answer.follow_up.timing is FollowUpTiming.AFTER_WRITE
        assert answer.follow_up.key_source is FollowUpKeySource.PRIMARY_KEY
        assert answer.follow_up.consistency is ReturningConsistency.SAME_TRANSACTION
        assert answer.follow_up.lock is FollowUpLock.NONE
        assert answer.follow_up.scope is ReturningScope.SINGLE

    def test_natural_key_reads_after_the_write_by_the_natural_key(self, dialect, monkeypatch):
        _hide_output(dialect, monkeypatch, DMLOperation.INSERT)
        answer = dialect.suggest_dml_returning(_table(STRING_KEY, natural_key=True))
        assert answer.mechanism is ReturningMechanism.FOLLOW_UP
        assert answer.consistency is ReturningConsistency.SAME_TRANSACTION
        assert answer.follow_up.timing is FollowUpTiming.AFTER_WRITE
        assert answer.follow_up.key_source is FollowUpKeySource.NATURAL_KEY
        assert answer.follow_up.lock is FollowUpLock.NONE

    def test_caller_key_wins_over_a_natural_key(self, dialect, monkeypatch):
        _hide_output(dialect, monkeypatch, DMLOperation.INSERT)
        answer = dialect.suggest_dml_returning(_table(caller_key=True, natural_key=True))
        assert answer.follow_up.key_source is FollowUpKeySource.PRIMARY_KEY

    def test_no_key_leaves_a_writable_table_with_no_mechanism(self, dialect, monkeypatch):
        _hide_output(dialect, monkeypatch, DMLOperation.INSERT)
        answer = dialect.suggest_dml_returning(_table(None))
        assert answer.writable is True
        assert answer.mechanism is ReturningMechanism.NONE
        assert answer.result is ReturningResult.NONE
        assert answer.columns is ReturningColumns.NONE
        assert answer.scope is ReturningScope.NONE
        assert answer.follow_up is None


class TestUpdateFollowUp:
    """UPDATE without OUTPUT re-reads after the write by key or predicate."""

    def test_caller_key_reads_after_the_write_by_the_primary_key(self, dialect, monkeypatch):
        _hide_output(dialect, monkeypatch, DMLOperation.UPDATE)
        answer = dialect.suggest_dml_returning(
            _table(caller_key=True, operation=DMLOperation.UPDATE)
        )
        assert answer.mechanism is ReturningMechanism.FOLLOW_UP
        assert answer.scope is ReturningScope.SINGLE
        assert answer.consistency is ReturningConsistency.SAME_TRANSACTION
        assert answer.follow_up.timing is FollowUpTiming.AFTER_WRITE
        assert answer.follow_up.key_source is FollowUpKeySource.PRIMARY_KEY
        assert answer.follow_up.lock is FollowUpLock.NONE

    def test_without_a_key_the_write_predicate_is_the_key(self, dialect, monkeypatch):
        _hide_output(dialect, monkeypatch, DMLOperation.UPDATE)
        answer = dialect.suggest_dml_returning(_table(operation=DMLOperation.UPDATE))
        assert answer.mechanism is ReturningMechanism.FOLLOW_UP
        assert answer.consistency is ReturningConsistency.SAME_TRANSACTION
        assert answer.follow_up.timing is FollowUpTiming.AFTER_WRITE
        assert answer.follow_up.key_source is FollowUpKeySource.WRITE_PREDICATE
        assert answer.follow_up.lock is FollowUpLock.NONE
        assert answer.follow_up.scope is ReturningScope.SINGLE

    def test_bulk_update_still_plans_one_follow_up_read(self, dialect, monkeypatch):
        _hide_output(dialect, monkeypatch, DMLOperation.UPDATE)
        answer = dialect.suggest_dml_returning(_table(bulk=True, operation=DMLOperation.UPDATE))
        assert answer.mechanism is ReturningMechanism.FOLLOW_UP
        assert answer.scope is ReturningScope.SINGLE
        assert answer.follow_up.scope is ReturningScope.SINGLE


class TestDeleteFollowUp:
    """DELETE without OUTPUT must capture the row before it disappears."""

    def test_caller_key_reads_before_the_delete_by_the_primary_key(self, dialect, monkeypatch):
        _hide_output(dialect, monkeypatch, DMLOperation.DELETE)
        answer = dialect.suggest_dml_returning(
            _table(caller_key=True, operation=DMLOperation.DELETE)
        )
        assert answer.mechanism is ReturningMechanism.FOLLOW_UP
        assert answer.scope is ReturningScope.SINGLE
        assert answer.consistency is ReturningConsistency.SAME_TRANSACTION
        assert answer.follow_up.timing is FollowUpTiming.BEFORE_WRITE
        assert answer.follow_up.key_source is FollowUpKeySource.PRIMARY_KEY
        assert answer.follow_up.consistency is ReturningConsistency.SAME_TRANSACTION
        assert answer.follow_up.lock is FollowUpLock.ROW

    def test_without_a_key_the_write_predicate_names_the_row(self, dialect, monkeypatch):
        _hide_output(dialect, monkeypatch, DMLOperation.DELETE)
        answer = dialect.suggest_dml_returning(_table(operation=DMLOperation.DELETE))
        assert answer.mechanism is ReturningMechanism.FOLLOW_UP
        assert answer.consistency is ReturningConsistency.SAME_TRANSACTION
        assert answer.follow_up.timing is FollowUpTiming.BEFORE_WRITE
        assert answer.follow_up.key_source is FollowUpKeySource.WRITE_PREDICATE
        assert answer.follow_up.lock is FollowUpLock.ROW
        assert answer.follow_up.scope is ReturningScope.SINGLE


class TestFollowUpInvariant:
    """Only FOLLOW_UP carries a recipe, and it must match the answer."""

    def test_every_follow_up_carries_the_executable_recipe(self, dialect, monkeypatch):
        for operation in ALL_OPERATIONS:
            _hide_output(dialect, monkeypatch, operation)
            for caller_key in (False, True):
                for natural_key in (False, True):
                    answer = dialect.suggest_dml_returning(
                        _table(
                            caller_key=caller_key,
                            natural_key=natural_key,
                            operation=operation,
                        )
                    )
                    if answer.mechanism is ReturningMechanism.FOLLOW_UP:
                        assert answer.follow_up is not None
                        assert answer.follow_up.timing is (
                            FollowUpTiming.BEFORE_WRITE
                            if operation is DMLOperation.DELETE
                            else FollowUpTiming.AFTER_WRITE
                        )
                        assert answer.scope is ReturningScope.SINGLE
                        assert answer.follow_up.scope is ReturningScope.SINGLE
                        assert answer.consistency is answer.follow_up.consistency
                        assert answer.consistency is ReturningConsistency.SAME_TRANSACTION
                        assert answer.follow_up.lock is (
                            FollowUpLock.ROW
                            if operation is DMLOperation.DELETE
                            else FollowUpLock.NONE
                        )
                    else:
                        assert answer.follow_up is None

    def test_only_a_pre_write_read_takes_a_row_lock(self, dialect, monkeypatch):
        """The DELETE pre-read locks; the INSERT/UPDATE after-read does not."""
        for operation in ALL_OPERATIONS:
            _hide_output(dialect, monkeypatch, operation)
            answer = dialect.suggest_dml_returning(_table(caller_key=True, operation=operation))
            assert answer.follow_up.consistency is ReturningConsistency.SAME_TRANSACTION
            expected = (
                FollowUpLock.ROW
                if answer.follow_up.timing is FollowUpTiming.BEFORE_WRITE
                else FollowUpLock.NONE
            )
            assert answer.follow_up.lock is expected

    def test_non_follow_up_answers_never_carry_a_recipe(self, dialect):
        for operation in ALL_OPERATIONS:
            for bulk in (False, True):
                answer = dialect.suggest_dml_returning(_table(bulk=bulk, operation=operation))
                assert answer.mechanism is not ReturningMechanism.FOLLOW_UP
                assert answer.follow_up is None
