# tests/rhosocial/activerecord_sqlserver_test/feature/backend/suggestion/conftest.py
"""Use the shared ``backend.suggestion`` environment chain.

The tree conftest publishes ``database_config`` / ``database`` / ``dialect``
(and their async variants) on top of this backend's own ``backend_scenario``;
each family only needs its tests imported below it.
"""
from rhosocial.activerecord.testsuite.feature.backend.suggestion.conftest import *  # noqa: F401,F403,E501
