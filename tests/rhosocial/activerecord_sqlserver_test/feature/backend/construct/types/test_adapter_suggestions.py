# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/types/test_adapter_suggestions.py
"""Offline coverage for SQLServerBackend type-adapter suggestions.

``suggest_data_adapters`` is pure logic over the adapter registry;
exercising it needs no live server and closes a noted coverage gap in
backend_mixin (see .claude/plan/2026-08-26/coverage-restoration.md).

The suggestion table has two levels: the framework's core defaults are the
base, and this backend merges its own pairs on top.  The assertions below
therefore describe the merged result, not the backend's override list alone.
"""
import uuid
from datetime import date, datetime, time
from decimal import Decimal

import pytest

from rhosocial.activerecord.backend.adapters import (
    BitString,
    Geometry,
    IPAddress,
    MacAddress,
    Multirange,
    Range,
    Vector,
)
from rhosocial.activerecord.backend.impl.sqlserver.backend import SQLServerBackend
from rhosocial.activerecord.backend.impl.sqlserver.config import SQLServerConnectionConfig

NEUTRAL_FAMILIES = (Geometry, Vector, BitString, Range, Multirange, MacAddress, IPAddress)


@pytest.fixture(scope="module")
def backend():
    config = SQLServerConnectionConfig(
        host="127.0.0.1",
        port=11433,
        database="master",
        username="sa",
        password="not-used-offline",
    )
    return SQLServerBackend(connection_config=config)


class TestDefaultAdapterSuggestions:
    def test_returns_mapping_for_registered_types(self, backend):
        suggestions = backend.suggest_data_adapters().table
        for py_type in (datetime, date, time, Decimal):
            assert py_type in suggestions, f"missing suggestion for {py_type}"

    def test_merged_table_keeps_core_defaults(self, backend):
        """The core table is the base; the backend completes it."""
        suggestions = backend.suggest_data_adapters().table
        for py_type in (bool, dict, list):
            assert py_type in suggestions, f"core default for {py_type} was dropped"

    def test_driver_native_types_stay_unregistered(self, backend):
        """int/float/str/bytes are intentionally not pre-registered."""
        suggestions = backend.suggest_data_adapters().table
        for py_type in (int, float, str, bytes):
            assert py_type not in suggestions

    def test_backend_overrides_win_over_core_defaults(self, backend):
        """SQL Server's own targets replace the core defaults per type."""
        suggestions = backend.suggest_data_adapters().table
        assert suggestions[bool].value[1] is bool
        assert suggestions[datetime].value[1] is datetime
        assert suggestions[Decimal].value[1] is Decimal

    def test_complex_types_map_to_string_storage(self, backend):
        suggestions = backend.suggest_data_adapters().table
        for py_type in (uuid.UUID, dict, list):
            _, db_type = suggestions[py_type].value
            assert db_type is str

    def test_neutral_families_map_to_text_carriers(self, backend):
        """Neutral families have no native SQL Server column; they use text."""
        suggestions = backend.suggest_data_adapters().table
        for py_type in NEUTRAL_FAMILIES:
            assert py_type in suggestions, f"missing neutral suggestion for {py_type}"
            _, db_type = suggestions[py_type].value
            assert db_type is str

    def test_each_call_returns_a_new_table(self, backend):
        """The merged table is cached; the answer is a fresh copy per call."""
        first = backend.suggest_data_adapters()
        second = backend.suggest_data_adapters()
        assert first is not second
        assert first.table is not second.table
        assert first.table == second.table
        first.table.clear()
        assert second.table


class _NotASuggestedAdapterType:
    """A Python type the adapter table does not list."""


class TestAdapterSuggestionVerdict:
    """``verdict`` reports the entry's status/state pair for one type."""

    def test_unlisted_answers_absent(self, backend):
        from rhosocial.activerecord.backend.suggestion import (
            SuggestionAnswerStatus,
            SuggestionValueState,
        )

        suggestion = backend.suggest_data_adapters()
        assert suggestion.verdict(_NotASuggestedAdapterType) == (
            SuggestionAnswerStatus.SATISFIED,
            SuggestionValueState.ABSENT,
        )

    def test_a_listed_table_answers_valued_and_absent(self, backend):
        from rhosocial.activerecord.backend.suggestion import (
            SuggestionAnswerStatus,
            SuggestionValueState,
        )

        suggestion = backend.suggest_data_adapters()
        assert suggestion.verdict(datetime) == (
            SuggestionAnswerStatus.SATISFIED,
            SuggestionValueState.VALUED,
        )
        assert suggestion.verdict(_NotASuggestedAdapterType) == (
            SuggestionAnswerStatus.SATISFIED,
            SuggestionValueState.ABSENT,
        )
