# tests/rhosocial/activerecord_sqlserver_test/feature/suggestions/test_generated_key_lifecycle.py
"""Bridge file for the suite's generated-key lifecycle scenario."""
import pytest

try:
    from rhosocial.activerecord.testsuite.feature.suggestions.test_generated_key_lifecycle import *  # noqa: F403
except ImportError:
    pytest.skip("suggestions testsuite not available", allow_module_level=True)
