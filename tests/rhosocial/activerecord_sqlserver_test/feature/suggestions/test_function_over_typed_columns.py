# tests/rhosocial/activerecord_sqlserver_test/feature/suggestions/test_function_over_typed_columns.py
"""Bridge file for the suite's function-over-typed-columns scenario."""
import pytest

try:
    from rhosocial.activerecord.testsuite.feature.suggestions.test_function_over_typed_columns import *  # noqa: F403
except ImportError:
    pytest.skip("suggestions testsuite not available", allow_module_level=True)
