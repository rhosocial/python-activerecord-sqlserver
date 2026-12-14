# tests/rhosocial/activerecord_sqlserver_test/feature/backend/suggestion/conftest.py
"""Use the shared ``backend.suggestion`` environment chain.

The tree conftest publishes ``database_config`` / ``database`` / ``dialect``
(and their async variants) on top of this backend's own ``backend_scenario``;
each family only needs its tests imported below it.
"""
import pytest

from rhosocial.activerecord.testsuite.feature.backend.suggestion.conftest import *  # noqa: F401,F403,E501


# The shared contracts name their environment after the family they exercise.
# The SQL Server suite answers each through the same adapted dialect (or the
# backend that carries it), so the aliases below are the whole bridge.
@pytest.fixture
def column_types_dialect(dialect):
    """The adapted dialect answers the column-type contract."""
    return dialect


@pytest.fixture
def data_adapters_backend(database):
    """The adapted backend answers the data-adapter contract."""
    return database


@pytest.fixture
def functions_dialect(dialect):
    """The adapted dialect answers the function-catalogue contract."""
    return dialect


@pytest.fixture
def generated_key_dialect(dialect):
    """The adapted dialect answers the generated-key contract."""
    return dialect


@pytest.fixture
def index_type_dialect(dialect):
    """The adapted dialect answers the index-type contract."""
    return dialect


@pytest.fixture
def string_concatenation_dialect(dialect):
    """The adapted dialect answers the string-concatenation contract."""
    return dialect


@pytest.fixture
def batch_limits_dialect(dialect):
    """The adapted dialect answers the batch-limit contract."""
    return dialect


@pytest.fixture
def isolation_levels_dialect(dialect):
    """The adapted dialect answers the isolation-level contract."""
    return dialect


@pytest.fixture
def change_point_dialect(dialect):
    """The adapted dialect answers the change-point contracts."""
    return dialect


@pytest.fixture
def table_options_dialect(dialect):
    """The adapted dialect answers the CREATE TABLE option contracts."""
    return dialect
