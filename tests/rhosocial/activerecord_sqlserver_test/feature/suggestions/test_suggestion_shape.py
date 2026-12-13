# tests/rhosocial/activerecord_sqlserver_test/feature/suggestions/test_suggestion_shape.py
"""Bridge file for the suite's cross-group suggestion-shape checks."""
import pytest

try:
    from rhosocial.activerecord.testsuite.feature.suggestions.test_suggestion_shape import *  # noqa: F403
except ImportError:
    pytest.skip("suggestions testsuite not available", allow_module_level=True)
