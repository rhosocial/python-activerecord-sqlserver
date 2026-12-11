# tests/rhosocial/activerecord_sqlserver_test/feature/conftest.py
"""
Pytest configuration for top-level feature tests.

Provides the `fixtures` / `async_fixtures` placeholders consumed by
`test_features{,_async}.py`. The bodies of those tests are `assert True`,
and the @requires_protocol / @requires_functions markers operate on the
test's own requested fixtures (here only `fixtures`), so a stub is enough.
"""

import pytest


@pytest.fixture
def fixtures():
    """Stub fixture for the protocol/function decorator smoke tests."""
    return None


@pytest.fixture
async def async_fixtures():
    """Async stub fixture for the protocol/function decorator smoke tests."""
    return None


def pytest_collection_modifyitems(items):
    """SQL Server-specific adjustments for the shared testsuite contracts.

    The backend's ``execute`` splits ``SET SHOWPLAN_*`` / ``SET STATISTICS *``
    into the exclusive batch each requires, so the generic ``test_explain``
    flow now sees plan rows and is left enabled.
    """
    for item in items:
        # SQL Server trims trailing spaces from CHAR/nchar comparisons, so the
        # shared error-handling contracts' exact round-trips of padded values
        # cannot hold. This is SQL Server's defined comparison semantics.
        if item.originalname in (
            "test_special_character_full_matrix",
            "test_comment_style_variation_immunity",
        ):
            item.add_marker(
                pytest.mark.skip(
                    reason="SQL Server trims trailing spaces; exact round-trip cannot hold"
                )
            )