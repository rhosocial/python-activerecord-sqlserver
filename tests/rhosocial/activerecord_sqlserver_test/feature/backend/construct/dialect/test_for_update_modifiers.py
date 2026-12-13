# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/dialect/test_for_update_modifiers.py
"""FOR UPDATE modifiers are answered, never silently dropped.

SQL Server renders row locking as table hints rather than a FOR UPDATE clause,
so the modifiers meet different fates: SKIP LOCKED maps to READPAST (2019+),
while NOWAIT and a column list have no rendering here. The latter two are
refused before the statement is built -- a dropped NOWAIT waits when the caller
asked not to, and a dropped OF list locks more rows than the caller named.

The query-level tests run without a server: gate checks happen before the
statement is rendered or sent, so a dialect object is all they need.
"""

from typing import ClassVar, Optional

import pytest
from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression import ForUpdateClause
from rhosocial.activerecord.base import FieldProxy
from rhosocial.activerecord.model import ActiveRecord

from rhosocial.activerecord.backend.impl.sqlserver.backend import SQLServerBackend
from rhosocial.activerecord.backend.impl.sqlserver.config import SQLServerConnectionConfig
from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect

VERSIONS = [(12, 0, 0), (16, 0, 0)]


class LockProbe(ActiveRecord):
    """A model bound to a dialect only; no statement reaches a server."""

    __primary_key__ = "id"

    c: ClassVar[FieldProxy] = FieldProxy()

    id: Optional[int] = None
    name: Optional[str] = None

    @classmethod
    def table_name(cls) -> str:
        return "lock_probe"


def _backend(version):
    """A backend whose dialect is built from the version, never connected."""
    config = SQLServerConnectionConfig(host="localhost", database="probe")
    return SQLServerBackend(connection_config=config, version=version)


@pytest.fixture(params=VERSIONS, ids=lambda version: ".".join(map(str, version)))
def probe(request):
    LockProbe.__backend__ = _backend(request.param)
    LockProbe.__connection_config__ = LockProbe.__backend__.config
    yield LockProbe
    LockProbe.__backend__ = None
    LockProbe.__connection_config__ = None


@pytest.fixture(params=VERSIONS, ids=lambda version: ".".join(map(str, version)))
def dialect(request):
    return SQLServerDialect(version=request.param)


def _must_not_render(*args, **kwargs):
    raise AssertionError("the clause was rendered; the gate should have refused first")


def test_for_update_of_is_false(dialect):
    """SQL Server has no OF clause, so the probe answers False."""
    assert dialect.supports_for_update_of() is False


def test_for_update_nowait_is_false(dialect):
    """The backend has no NOWAIT rendering, so the probe answers False."""
    assert dialect.supports_for_update_nowait() is False


def test_query_refuses_of_columns_before_rendering(probe, monkeypatch):
    monkeypatch.setattr(probe.backend().dialect, "format_for_update_clause", _must_not_render)
    with pytest.raises(UnsupportedFeatureError, match="FOR UPDATE OF"):
        probe.query().for_update(of_columns=["id"])


def test_query_refuses_nowait_before_rendering(probe, monkeypatch):
    monkeypatch.setattr(probe.backend().dialect, "format_for_update_clause", _must_not_render)
    with pytest.raises(UnsupportedFeatureError, match="FOR UPDATE NOWAIT"):
        probe.query().for_update(nowait=True)


def test_query_refuses_skip_locked_below_2019(monkeypatch):
    """READPAST is gated to 2019+, so 2012 refuses it at the call, not at send."""
    LockProbe.__backend__ = _backend((12, 0, 0))
    LockProbe.__connection_config__ = LockProbe.__backend__.config
    monkeypatch.setattr(LockProbe.backend().dialect, "format_for_update_clause", _must_not_render)
    try:
        with pytest.raises(UnsupportedFeatureError, match="FOR UPDATE SKIP LOCKED"):
            LockProbe.query().for_update(skip_locked=True)
    finally:
        LockProbe.__backend__ = None
        LockProbe.__connection_config__ = None


def test_query_renders_skip_locked_from_2019():
    LockProbe.__backend__ = _backend((16, 0, 0))
    LockProbe.__connection_config__ = LockProbe.__backend__.config
    try:
        clause = LockProbe.query().for_update(skip_locked=True)._for_update_clause
        sql, params = clause.to_sql()
        assert sql == "WITH (UPDLOCK, ROWLOCK, READPAST)"
        assert params == ()
    finally:
        LockProbe.__backend__ = None
        LockProbe.__connection_config__ = None


def test_renderer_refuses_of_columns(dialect):
    clause = ForUpdateClause(dialect, of_columns=["id"])
    with pytest.raises(UnsupportedFeatureError, match="FOR UPDATE OF"):
        dialect.format_for_update_clause(clause)
    with pytest.raises(UnsupportedFeatureError, match="FOR UPDATE OF"):
        clause.to_sql()


def test_renderer_refuses_nowait(dialect):
    clause = ForUpdateClause(dialect, nowait=True)
    with pytest.raises(UnsupportedFeatureError, match="FOR UPDATE NOWAIT"):
        dialect.format_for_update_clause(clause)
    with pytest.raises(UnsupportedFeatureError, match="FOR UPDATE NOWAIT"):
        clause.to_sql()


def test_renderer_refuses_skip_locked_below_2019():
    dialect = SQLServerDialect(version=(12, 0, 0))
    clause = ForUpdateClause(dialect, skip_locked=True)
    with pytest.raises(UnsupportedFeatureError, match="FOR UPDATE SKIP LOCKED"):
        dialect.format_for_update_clause(clause)


def test_renderer_renders_skip_locked_from_2019():
    dialect = SQLServerDialect(version=(16, 0, 0))
    sql, params = dialect.format_for_update_clause(ForUpdateClause(dialect, skip_locked=True))
    assert sql == "WITH (UPDLOCK, ROWLOCK, READPAST)"
    assert params == ()


def test_empty_of_columns_is_not_a_restriction(dialect):
    """An empty list names nothing, so it does not widen or narrow the lock."""
    sql, params = dialect.format_for_update_clause(ForUpdateClause(dialect, of_columns=[]))
    assert sql == "WITH (UPDLOCK, ROWLOCK)"
    assert params == ()
