# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/dialect/test_batch_limits_suggestion.py
"""Offline contract tests for SQL Server's batch-limits suggestion.

No server is needed: the suggestion is a pure value. These tests pin the
engine's documented parameter ceiling, the row arithmetic the mixed-in sizing
policy performs with it, the protocol registration, and the module that owns
the implementation.
"""

import dataclasses

import pytest

from rhosocial.activerecord.backend.impl.sqlserver.backend.backend import (
    SQLServerUnicodeDialect,
)
from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect
from rhosocial.activerecord.backend.suggestion import BatchLimitsSuggestion
from rhosocial.activerecord.backend.suggestion.protocols import (
    BatchLimitsSuggestionSupport,
)

_SUGGESTION_PACKAGE = "rhosocial.activerecord.backend.impl.sqlserver.suggestion"

pytestmark = [pytest.mark.feature, pytest.mark.backend]


@pytest.fixture
def dialect():
    return SQLServerDialect(version=(16, 0, 0))


class TestProtocolRegistration:
    def test_both_dialects_satisfy_the_protocol(self, dialect):
        unicode_dialect = SQLServerUnicodeDialect((16, 0, 0))
        assert isinstance(dialect, BatchLimitsSuggestionSupport)
        assert isinstance(unicode_dialect, BatchLimitsSuggestionSupport)
        assert callable(dialect.suggest_batch_limits)
        assert callable(unicode_dialect.suggest_batch_limits)

    def test_implementation_lives_in_the_suggestion_package(self, dialect):
        method = dialect.suggest_batch_limits
        owner = type(dialect).suggest_batch_limits
        assert owner.__module__.startswith(_SUGGESTION_PACKAGE + ".")
        assert owner.__module__.endswith("batch_limits_suggestion")
        assert method.__func__.__module__ == owner.__module__

    def test_answer_is_a_frozen_suggestion(self, dialect):
        answer = dialect.suggest_batch_limits()
        assert isinstance(answer, BatchLimitsSuggestion)
        assert dataclasses.is_dataclass(answer)
        with pytest.raises(dataclasses.FrozenInstanceError):
            answer.max_parameters = 100


class TestStatementCeiling:
    def test_the_answer_is_the_documented_parameter_ceiling(self, dialect):
        limits = dialect.suggest_batch_limits()
        assert limits.max_parameters == 2100

    def test_only_the_parameter_limit_is_claimed(self, dialect):
        limits = dialect.suggest_batch_limits()
        assert limits.max_rows is None
        assert limits.default_rows is None
        assert limits.default_batch_size(100) == 100

    @pytest.mark.parametrize(
        "parameters_per_row,expected_rows",
        [(3, 700), (4, 525), (7, 300), (0, None), (2101, 0)],
        ids=("three", "four", "seven", "none", "over-budget"),
    )
    def test_rows_per_batch_divides_the_budget(self, dialect, parameters_per_row, expected_rows):
        assert dialect.suggest_batch_limits().rows_per_batch(parameters_per_row) == expected_rows
