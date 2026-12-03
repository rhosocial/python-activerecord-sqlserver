# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/dialect/test_dml_returning_suggestion.py
"""Offline contract tests for SQL Server's DML-returning suggestion.

No server is needed: the suggestion is a pure value. These tests pin the
OUTPUT answer for every table shape, the view refusal, the follow-up fallback
that only applies when OUTPUT is unavailable, and the module that owns the
implementation.
"""

import dataclasses

import pytest

from rhosocial.activerecord.backend.impl.sqlserver.backend.backend import (
    SQLServerUnicodeDialect,
)
from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect
from rhosocial.activerecord.backend.suggestion import (
    DMLReturningRequest,
    DMLReturningSuggestion,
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
COMPOSITE_KEY = PrimaryKeyShape(
    columns=("tenant_id", "id"), integer=True, database_generated=False
)

pytestmark = [pytest.mark.feature, pytest.mark.backend]


@pytest.fixture
def dialect():
    return SQLServerDialect(version=(16, 0, 0))


def _table(pk=INTEGER_KEY, *, bulk=False, natural_key=False, caller_key=False):
    return DMLReturningRequest(
        object_kind=ObjectKind.TABLE,
        primary_key=pk,
        natural_key=natural_key,
        caller_key=caller_key,
        bulk=bulk,
    )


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

    def test_view_refusal_does_not_depend_on_key_shape_or_bulk(self, dialect):
        for pk in (INTEGER_KEY, STRING_KEY, COMPOSITE_KEY, None):
            for bulk in (False, True):
                answer = dialect.suggest_dml_returning(
                    DMLReturningRequest(
                        object_kind=ObjectKind.VIEW,
                        primary_key=pk,
                        natural_key=True,
                        caller_key=True,
                        bulk=bulk,
                    )
                )
                assert answer.writable is False
                assert answer.mechanism is ReturningMechanism.NONE


class TestTableOutput:
    def test_table_single_row_uses_output(self, dialect):
        answer = dialect.suggest_dml_returning(_table())
        assert answer.writable is True
        assert answer.mechanism is ReturningMechanism.OUTPUT
        assert answer.result is ReturningResult.ROW
        assert answer.columns is ReturningColumns.ANY
        assert answer.value_type is ReturningValueType.ANY
        assert answer.scope is ReturningScope.SINGLE
        assert answer.consistency is ReturningConsistency.NONE

    def test_table_bulk_returns_per_row(self, dialect):
        answer = dialect.suggest_dml_returning(_table(bulk=True))
        assert answer.mechanism is ReturningMechanism.OUTPUT
        assert answer.scope is ReturningScope.PER_ROW

    def test_output_is_not_returning_into_despite_the_probe(self, dialect):
        # ``supports_returning_into`` describes a placement option inside
        # OUTPUT; it must not be read as a bound RETURNING INTO mechanism.
        assert dialect.supports_returning_into() is True
        answer = dialect.suggest_dml_returning(_table())
        assert answer.mechanism is ReturningMechanism.OUTPUT
        assert answer.mechanism is not ReturningMechanism.RETURNING_INTO

    @pytest.mark.parametrize(
        "pk",
        (INTEGER_KEY, STRING_KEY, COMPOSITE_KEY, None),
        ids=("integer", "string", "composite", "keyless"),
    )
    def test_every_primary_key_shape_still_uses_output(self, dialect, pk):
        for bulk in (False, True):
            answer = dialect.suggest_dml_returning(_table(pk, bulk=bulk))
            assert answer.writable is True
            assert answer.mechanism is ReturningMechanism.OUTPUT
            assert answer.result is ReturningResult.ROW
            assert answer.columns is ReturningColumns.ANY
            assert answer.value_type is ReturningValueType.ANY
            assert answer.scope is (
                ReturningScope.PER_ROW if bulk else ReturningScope.SINGLE
            )

    @pytest.mark.parametrize(
        "pk",
        (INTEGER_KEY, STRING_KEY, COMPOSITE_KEY, None),
        ids=("integer", "string", "composite", "keyless"),
    )
    def test_no_shape_ever_selects_last_insert_id(self, dialect, pk):
        for bulk in (False, True):
            for natural_key in (False, True):
                answer = dialect.suggest_dml_returning(
                    _table(pk, bulk=bulk, natural_key=natural_key)
                )
                assert answer.mechanism is not ReturningMechanism.LAST_INSERT_ID
                assert answer.result is not ReturningResult.SCALAR
                assert answer.value_type is not ReturningValueType.INTEGER


class TestOutputUnavailableFallback:
    """A follow-up read is honest only when OUTPUT itself is unavailable."""

    def test_known_key_falls_back_to_follow_up(self, dialect, monkeypatch):
        monkeypatch.setattr(dialect, "supports_returning_insert", lambda: False)
        answer = dialect.suggest_dml_returning(_table(STRING_KEY, natural_key=True))
        assert answer.writable is True
        assert answer.mechanism is ReturningMechanism.FOLLOW_UP
        assert answer.result is ReturningResult.ROW
        assert answer.columns is ReturningColumns.ANY
        assert answer.value_type is ReturningValueType.ANY
        assert answer.scope is ReturningScope.SINGLE
        assert answer.consistency is ReturningConsistency.SAME_TRANSACTION

    def test_caller_key_also_allows_the_fallback(self, dialect, monkeypatch):
        monkeypatch.setattr(dialect, "supports_returning_insert", lambda: False)
        answer = dialect.suggest_dml_returning(_table(COMPOSITE_KEY, caller_key=True))
        assert answer.mechanism is ReturningMechanism.FOLLOW_UP

    def test_no_key_leaves_a_writable_table_with_no_mechanism(self, dialect, monkeypatch):
        monkeypatch.setattr(dialect, "supports_returning_insert", lambda: False)
        answer = dialect.suggest_dml_returning(_table(None))
        assert answer.writable is True
        assert answer.mechanism is ReturningMechanism.NONE
        assert answer.result is ReturningResult.NONE
        assert answer.columns is ReturningColumns.NONE
        assert answer.scope is ReturningScope.NONE
