# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/cli/test_cli_explain.py
"""Offline contract tests for the SQL Server ``explain`` backend CLI.

The shared ``rhosocial.activerecord.backend.cli.explain`` owns the command;
this backend supplies only the connection flags and backend factories. The
fakes below carry a real ``SQLServerDialect``, so the plan SQL is rendered by
the actual dialect (``SET SHOWPLAN_TEXT`` / ``SET SHOWPLAN_XML`` /
``SET STATISTICS *``) while every connection and execution boundary is
recorded instead of reached. No SQL Server is required.

Assertions always ask for ``-o json`` (or inspect the exit code directly), so
whether the optional ``rich`` package is installed does not change the
contract being pinned down.
"""

import argparse
import io
import json
from types import SimpleNamespace

import pytest

from rhosocial.activerecord.backend.cli import explain as shared
from rhosocial.activerecord.backend.impl.sqlserver.cli import (
    COMMAND_NAMES,
    explain as explain_mod,
    get_handler,
    register_commands,
)
from rhosocial.activerecord.backend.impl.sqlserver.config import (
    SQLServerConnectionConfig,
)
from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect
from rhosocial.activerecord.backend.schema import StatementType


class FakeBackend:
    """A backend whose dialect is real and whose lifecycle is recorded."""

    def __init__(self, dialect):
        self.dialect = dialect
        self.executed = []
        self.connected = False
        self.disconnected = False
        self._connection = None

    def connect(self):
        self.connected = True
        self._connection = object()

    def introspect_and_adapt(self):
        pass

    def execute(self, sql, params=None, options=None):
        self.executed.append((sql, params, options))
        return SimpleNamespace(
            data=[{"StmtText": "Clustered Index Scan (OBJECT:([users]))"}],
            duration=0.01,
        )

    def _execute_explain_actual(self, sql, params=None, *, xml=False):
        switch = "STATISTICS XML" if xml else "STATISTICS PROFILE"
        self.executed.append((f"SET {switch} ON; {sql}", params, "actual"))
        return SimpleNamespace(
            data=[{"StmtText": "Clustered Index Scan (OBJECT:([users]))"}],
            duration=0.01,
            sql=sql,
        )

    def disconnect(self):
        self.connected = False
        self.disconnected = True
        self._connection = None


class FakeAsyncBackend(FakeBackend):
    """The same recording backend with the asynchronous lifecycle."""

    async def connect(self):
        self.connected = True
        self._connection = object()

    async def introspect_and_adapt(self):
        pass

    async def execute(self, sql, params=None, options=None):
        self.executed.append((sql, params, options))
        return SimpleNamespace(
            data=[{"StmtText": "Clustered Index Scan (OBJECT:([users]))"}],
            duration=0.01,
        )

    async def _execute_explain_actual(self, sql, params=None, *, xml=False):
        switch = "STATISTICS XML" if xml else "STATISTICS PROFILE"
        self.executed.append((f"SET {switch} ON; {sql}", params, "actual"))
        return SimpleNamespace(
            data=[{"StmtText": "Clustered Index Scan (OBJECT:([users]))"}],
            duration=0.01,
            sql=sql,
        )

    async def disconnect(self):
        self.connected = False
        self.disconnected = True
        self._connection = None


@pytest.fixture
def sync_backend(monkeypatch):
    backend = FakeBackend(SQLServerDialect((16, 0, 0)))
    configs = []

    def factory(**kwargs):
        configs.append(kwargs["connection_config"])
        return backend

    monkeypatch.setattr(explain_mod, "SQLServerBackend", factory)
    return backend, configs


@pytest.fixture
def async_backend(monkeypatch):
    backend = FakeAsyncBackend(SQLServerDialect((16, 0, 0)))
    configs = []

    def factory(**kwargs):
        configs.append(kwargs["connection_config"])
        return backend

    monkeypatch.setattr(explain_mod, "AsyncSQLServerBackend", factory)
    return backend, configs


@pytest.fixture
def parser():
    root = argparse.ArgumentParser()
    subparsers = root.add_subparsers(dest="command", required=True)
    explain_mod.create_parser(subparsers)
    return root


def _subparser(root, name):
    for action in root._actions:
        if isinstance(action, argparse._SubParsersAction):
            return action.choices[name]
    raise AssertionError("no subparsers")


def _run(parser, argv, adapter=explain_mod._ADAPTER):
    args = parser.parse_args(argv)
    out = io.StringIO()
    return shared.run(args, adapter, out=out), out.getvalue()


# ---------------------------------------------------------------------------
# Registration and parser surface
# ---------------------------------------------------------------------------


class TestExplainRegistration:
    def test_registry_lists_and_dispatches_explain(self):
        assert "explain" in COMMAND_NAMES
        assert get_handler("explain") is explain_mod.handle

        root = argparse.ArgumentParser()
        subparsers = root.add_subparsers(dest="command")
        register_commands(subparsers)
        args = root.parse_args(["explain", "SELECT 1"])
        assert args.command == "explain"

    def test_parser_carries_the_shared_option_surface(self, parser):
        sub = _subparser(parser, "explain")
        dests = {action.dest for action in sub._actions}
        assert {
            "sql",
            "file",
            "named_query",
            "analyze",
            "plan_format",
            "dry_run",
            "force",
            "params",
            "is_async",
            "host",
            "port",
            "database",
        } <= dests

        help_text = sub.format_help()
        for option in (
            "--analyze",
            "--verbose",
            "--buffers",
            "--timing",
            "--plan-format",
            "--dry-run",
            "--force",
            "--named-query",
            "--async",
            "--host",
            "--database",
        ):
            assert option in help_text

    def test_help_mentions_explain(self):
        root = argparse.ArgumentParser()
        subparsers = root.add_subparsers(dest="command")
        register_commands(subparsers)
        assert "explain" in root.format_help()


# ---------------------------------------------------------------------------
# Adapter factories
# ---------------------------------------------------------------------------


class TestExplainAdapter:
    def test_sync_factory_is_unconnected_and_uses_connection_flags(self, parser, sync_backend):
        backend, configs = sync_backend
        args = parser.parse_args(
            [
                "explain",
                "--host",
                "db.example",
                "--port",
                "1444",
                "--database",
                "app",
                "--user",
                "alice",
                "--password",
                "secret",
                "SELECT 1",
            ]
        )
        assert explain_mod._ADAPTER.open_sync_backend(args) is backend
        assert backend.connected is False
        assert backend._connection is None

        config = configs[0]
        assert isinstance(config, SQLServerConnectionConfig)
        assert config.host == "db.example"
        assert config.port == 1444
        assert config.database == "app"
        assert config.username == "alice"

    def test_async_factory_is_unconnected_and_uses_connection_flags(self, parser, async_backend):
        backend, configs = async_backend
        args = parser.parse_args(["explain", "--async", "--database", "app", "SELECT 1"])
        assert explain_mod._ADAPTER.open_async_backend(args) is backend
        assert backend.connected is False
        assert backend._connection is None
        assert configs[0].database == "app"

    def test_connection_args_match_the_shared_parser(self, parser):
        # ``add_connection_args`` is the same helper every SQL Server
        # subcommand uses; --named-connection and --conn-param ride along.
        args = parser.parse_args(["explain", "--named-connection", "app.connections.db", "SELECT 1"])
        assert args.named_connection == "app.connections.db"
        assert args.connection_params == []


# ---------------------------------------------------------------------------
# Dispatch: sync and async
# ---------------------------------------------------------------------------


class TestExplainDispatch:
    def test_raw_sql_runs_the_sqlserver_showplan(self, parser, sync_backend):
        backend, _ = sync_backend
        code, output = _run(parser, ["explain", "-o", "json", "SELECT [id] FROM [users]"])

        assert code == shared.EXIT_ACTION
        assert json.loads(output) == [{"StmtText": "Clustered Index Scan (OBJECT:([users]))"}]
        sql, params, options = backend.executed[0]
        assert sql.startswith("SET SHOWPLAN_TEXT ON;")
        assert "SELECT [id] FROM [users]" in sql
        assert params == ()
        assert options.stmt_type == StatementType.EXPLAIN
        assert backend.connected is False
        assert backend.disconnected is True

    @pytest.mark.parametrize(
        ("argv_tail", "prefix"),
        [
            (["--plan-format", "text", "SELECT 1"], "SET SHOWPLAN_TEXT ON;"),
            (["--plan-format", "xml", "SELECT 1"], "SET SHOWPLAN_XML ON;"),
            (
                ["--analyze", "SELECT 1"],
                "SET STATISTICS PROFILE ON;",
            ),
            (
                ["--analyze", "--plan-format", "xml", "SELECT 1"],
                "SET STATISTICS XML ON;",
            ),
        ],
        ids=["showplan-text", "showplan-xml", "statistics-profile", "statistics-xml"],
    )
    def test_plan_format_reaches_the_dialect(self, parser, sync_backend, argv_tail, prefix):
        backend, _ = sync_backend
        code, _ = _run(parser, ["explain", "-o", "json", *argv_tail])
        assert code == shared.EXIT_ACTION
        assert backend.executed[0][0].startswith(prefix)

    def test_sql_from_file_uses_the_dialect_path(self, parser, sync_backend, tmp_path):
        backend, _ = sync_backend
        path = tmp_path / "plan.sql"
        path.write_text("SELECT 1", encoding="utf-8")
        code, _ = _run(parser, ["explain", "-o", "json", "--file", str(path)])
        assert code == shared.EXIT_ACTION
        assert backend.executed[0][0].startswith("SET SHOWPLAN_TEXT ON;")

    def test_async_dispatch_executes_and_disconnects(self, parser, async_backend):
        backend, _ = async_backend
        code, output = _run(parser, ["explain", "--async", "-o", "json", "SELECT 1"])

        assert code == shared.EXIT_ACTION
        assert json.loads(output)[0]["StmtText"].startswith("Clustered Index Scan")
        assert backend.executed[0][0].startswith("SET SHOWPLAN_TEXT ON;")
        assert backend.executed[0][2].stmt_type == StatementType.EXPLAIN
        assert backend.disconnected is True

    def test_dry_run_prints_the_batch_and_executes_nothing(self, parser, sync_backend):
        backend, _ = sync_backend
        code, output = _run(
            parser,
            ["explain", "--dry-run", "--analyze", "--force", "UPDATE [users] SET [id] = 1"],
        )
        assert code == shared.EXIT_ACTION
        assert output.startswith("SET STATISTICS PROFILE ON;")
        assert "UPDATE [users] SET [id] = 1" in output
        assert "Params: ()" in output
        assert backend.executed == []
        assert backend.disconnected is True


# ---------------------------------------------------------------------------
# Usage refusals and capability gates
# ---------------------------------------------------------------------------


class TestExplainUsage:
    def test_multiple_statements_are_refused(self, parser, sync_backend, capsys):
        backend, _ = sync_backend
        code, _ = _run(parser, ["explain", "SELECT 1; SELECT 2"])
        assert code == shared.EXIT_USAGE
        assert "multiple SQL statements" in capsys.readouterr().err
        assert backend.executed == []

    def test_already_explain_sql_is_refused(self, parser, sync_backend):
        backend, _ = sync_backend
        code, _ = _run(parser, ["explain", "EXPLAIN SELECT 1"])
        assert code == shared.EXIT_USAGE
        assert backend.executed == []

    def test_analyze_on_dml_requires_force(self, parser, sync_backend, capsys):
        backend, _ = sync_backend
        code, _ = _run(parser, ["explain", "--analyze", "DELETE FROM [users]"])
        assert code == shared.EXIT_USAGE
        assert "pass --force" in capsys.readouterr().err
        assert backend.executed == []

    def test_force_lets_analyze_run_on_dml(self, parser, sync_backend):
        backend, _ = sync_backend
        code, _ = _run(
            parser,
            ["explain", "--analyze", "--force", "-o", "json", "DELETE FROM [users]"],
        )
        assert code == shared.EXIT_ACTION
        assert backend.executed[0][0].startswith("SET STATISTICS PROFILE ON;")

    def test_missing_file_is_a_usage_error(self, parser, sync_backend, capsys):
        backend, _ = sync_backend
        code, _ = _run(parser, ["explain", "--file", "no-such-file.sql"])
        assert code == shared.EXIT_USAGE
        assert "file not found" in capsys.readouterr().err
        assert backend.executed == []

    def test_named_query_conflicts_with_sql(self, parser, sync_backend, capsys):
        backend, _ = sync_backend
        code, _ = _run(
            parser,
            ["explain", "--named-query", "app.queries.select_users", "SELECT 1"],
        )
        assert code == shared.EXIT_USAGE
        assert "cannot be combined" in capsys.readouterr().err
        assert backend.executed == []

    @pytest.mark.parametrize(
        "argv_tail",
        [
            ["--plan-format", "json", "SELECT 1"],
            ["--plan-format", "yaml", "SELECT 1"],
            ["--buffers", "SELECT 1"],
            ["--verbose", "SELECT 1"],
            ["--costs", "off", "SELECT 1"],
        ],
        ids=["format-json", "format-yaml", "buffers", "verbose", "costs-off"],
    )
    def test_options_sqlserver_cannot_map_are_refused(self, parser, sync_backend, capsys, argv_tail):
        backend, _ = sync_backend
        code, _ = _run(parser, ["explain", *argv_tail])
        assert code == shared.EXIT_REFUSED
        assert "Error:" in capsys.readouterr().err
        assert backend.executed == []


def test_handle_translates_a_nonzero_code_to_systemexit(parser, sync_backend, capsys):
    _, _ = sync_backend
    args = parser.parse_args(["explain", "EXPLAIN SELECT 1"])
    with pytest.raises(SystemExit) as exc:
        explain_mod.handle(args)
    assert exc.value.code == shared.EXIT_USAGE
    assert "already an EXPLAIN" in capsys.readouterr().err
