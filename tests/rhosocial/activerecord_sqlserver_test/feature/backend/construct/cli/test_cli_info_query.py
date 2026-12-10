# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/cli/test_cli_info_query.py
"""Offline black-box tests for the ``info`` and ``query`` subcommands.

``info`` runs against its default offline dialect (explicit ``--version``),
a faked successful connection, and a failing connection fallback.
``query`` covers every SQL-source dispatch branch (positional / --file /
stdin / none), the sync/async split, result-shape branches and error exits
with a fake backend; no live server is required.
"""
import argparse
import io
import json
import sys
from types import SimpleNamespace

import pytest

from rhosocial.activerecord.backend.cli import info as info_cli
from rhosocial.activerecord.backend.cli import partition as partition_cli
from rhosocial.activerecord.backend.dialect.capabilities import suggestion_protocols
from rhosocial.activerecord.backend.errors import ConnectionError, QueryError
from rhosocial.activerecord.backend.impl.sqlserver.backend import async_backend as async_backend_mod
from rhosocial.activerecord.backend.impl.sqlserver.cli import info as info_mod
from rhosocial.activerecord.backend.impl.sqlserver.cli import query as query_mod
from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect
from support.rich_env import no_rich

pytestmark = no_rich


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    import os

    for key in list(os.environ):
        if key.startswith("SQLSERVER_"):
            monkeypatch.delenv(key, raising=False)


def make_args(create_parser, argv):
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command")
    create_parser(sub)
    return parser.parse_args(argv)


# ---------------------------------------------------------------------------
# info subcommand
# ---------------------------------------------------------------------------


def _info_parser():
    root = argparse.ArgumentParser()
    sub = root.add_subparsers(dest="command")
    info_mod.create_parser(sub)
    return root


def _run_info(argv):
    args = _info_parser().parse_args(["info", *argv])
    out = io.StringIO()
    code = info_cli.run(args, info_mod.ADAPTER, out=out)
    return code, out.getvalue()


def _json_info(argv):
    code, output = _run_info([*argv, "-o", "json"])
    assert code == info_cli.EXIT_ACTION
    return json.loads(output)


class TestInfoParserContract:
    def test_defaults(self):
        args = _info_parser().parse_args(["info"])
        assert args.format == "table"
        assert args.verbose == 0
        assert args.version is None
        assert args.port == 1433
        assert args.sections == []
        assert args.all_sections is False

    def test_output_choices_table_json(self):
        assert _info_parser().parse_args(["info", "-o", "json"]).format == "json"
        assert _info_parser().parse_args(["info", "--format", "table"]).format == "table"
        with pytest.raises(SystemExit):
            _info_parser().parse_args(["info", "-o", "csv"])

    def test_version_arg_and_verbose(self):
        args = _info_parser().parse_args(["info", "--version", "14.0.0", "-vv"])
        assert args.version == "14.0.0"
        assert args.verbose == 2

    @pytest.mark.parametrize("argv", (["bogus"], ["--bogus"]))
    def test_unknown_section_or_flag_exits_two(self, argv):
        with pytest.raises(SystemExit) as excinfo:
            _info_parser().parse_args(["info", *argv])
        assert excinfo.value.code == 2


class TestInfoIdentityCard:
    def test_card_is_short_and_identifies_the_backend(self):
        code, output = _run_info([])
        assert code == info_cli.EXIT_ACTION
        lines = [line for line in output.splitlines() if line.strip()]
        assert len(lines) <= 10
        for label in (
            "backend:",
            "dialect:",
            "version:",
            "connection:",
            "protocol families:",
            "capability groups:",
            "partition:",
        ):
            assert label in output

    def test_card_reports_the_simulated_default(self):
        card = _json_info([])
        assert set(card) == {"backend", "dialect", "version", "connection", "counts", "partition"}
        assert card["backend"] == "SQL Server"
        assert card["version"] == {
            "version": "16.0.0",
            "tuple": [16, 0, 0],
            "source": "simulated",
        }
        assert card["connection"]["target"] == "localhost:1433/master"
        assert card["connection"]["connected"] is False

    def test_card_counts_match_the_adapter(self):
        card = _json_info([])
        families = len(info_mod.ADAPTER.protocol_families()) + (
            1 if info_mod.ADAPTER.vendor_protocols() else 0
        )
        assert card["counts"]["protocol_families"] == families
        partition = _json_info(["partition"])["partition"]
        assert card["partition"]["operations"] == len(partition["operations"])
        assert card["partition"]["implemented"] == sum(
            1 for row in partition["operations"] if row["implemented"]
        )


class TestInfoSections:
    @pytest.mark.parametrize("section", info_cli.SECTIONS)
    def test_each_section_prints_something(self, section):
        code, output = _run_info([section])
        assert code == info_cli.EXIT_ACTION
        assert output.strip()

    def test_version_section_reports_tuple_and_source(self):
        section = _json_info(["version"])["version"]
        assert section["source"] == "simulated"
        assert len(section["tuple"]) == 3
        assert section["version"] == ".".join(str(part) for part in section["tuple"])

    def test_version_flag_simulates_a_server_version(self):
        section = _json_info(["version", "--version", "14.0.7"])["version"]
        assert section == {"version": "14.0.7", "tuple": [14, 0, 7], "source": "simulated"}

    def test_version_flag_changes_dialect_capabilities(self):
        old = _json_info(["protocols", "--family", "Data Types", "--version", "11.0.0"])
        new = _json_info(["protocols", "--family", "Data Types", "--version", "13.0.0"])
        old_json = old["protocols"]["families"]["Data Types"]["JSONSupport"]
        new_json = new["protocols"]["families"]["Data Types"]["JSONSupport"]
        assert old_json["supported"] < new_json["supported"]

    def test_connection_section_reports_the_target_without_secrets(self):
        connection = _json_info(["connection", "--password", "Password123!"])["connection"]
        assert connection["target"] == "localhost:1433/master"
        assert connection["connected"] is False
        assert "password" not in connection
        assert "password123" not in json.dumps(connection).lower()

    def test_json_envelope_holds_only_the_requested_sections(self):
        payload = _json_info(["connection", "version"])
        assert list(payload) == ["version", "connection"]

    @pytest.mark.parametrize("argv", (["all"], ["--all"]))
    def test_all_expands_to_every_section(self, argv):
        assert list(_json_info(argv)) == list(info_cli.SECTIONS)


class TestInfoCapabilities:
    def test_a_group_can_be_selected(self):
        full = _json_info(["capabilities"])["capabilities"]
        group = next(iter(full["groups"]))
        selected = _json_info(["capabilities", "--group", group])["capabilities"]
        assert list(selected["groups"]) == [group]
        assert selected["missing_groups"] == []
        assert selected["totals"]["groups"] == 1

    def test_an_unknown_group_is_reported_not_dropped(self):
        code, output = _run_info(["capabilities", "--group", "generic:not-a-group"])
        assert code == info_cli.EXIT_ACTION
        assert "not supported by this backend: group generic:not-a-group" in output

    def test_member_detail_needs_double_verbose(self):
        plain = _json_info(["capabilities"])["capabilities"]
        detailed = _json_info(["capabilities", "-vv"])["capabilities"]
        assert all("member_detail" not in stats for stats in plain["groups"].values())
        assert any("member_detail" in stats for stats in detailed["groups"].values())


class TestInfoProtocols:
    def test_a_family_can_be_selected(self):
        full = _json_info(["protocols"])["protocols"]
        family = next(iter(full["families"]))
        selected = _json_info(["protocols", "--family", family])["protocols"]
        assert list(selected["families"]) == [family]
        assert selected["missing_families"] == []

    def test_an_unknown_family_is_reported_not_dropped(self):
        code, output = _run_info(["protocols", "--family", "No Such Family"])
        assert code == info_cli.EXIT_ACTION
        assert "not supported by this backend: family No Such Family" in output

    def test_vendor_protocols_get_their_own_family(self):
        section = _json_info(["protocols"])["protocols"]
        assert "SQL Server-specific" in section["families"]
        assert section["families"]["SQL Server-specific"]
        assert "SQL Server Native" not in section["families"]

    def test_member_detail_is_hidden_by_default(self):
        plain = _json_info(["protocols"])["protocols"]
        detailed = _json_info(["protocols", "-v"])["protocols"]
        plain_entries = [
            entry for family in plain["families"].values() for entry in family.values()
        ]
        detailed_entries = [
            entry for family in detailed["families"].values() for entry in family.values()
        ]
        assert all("methods" not in entry for entry in plain_entries)
        assert any("methods" in entry for entry in detailed_entries)


class TestInfoPartitionAndSuggestions:
    def test_partition_equals_the_partition_cli_payload(self):
        expected = partition_cli._status_payload(SQLServerDialect((16, 0, 0)))
        assert _json_info(["partition"])["partition"] == expected

    def test_suggestions_are_grouped_and_explained(self):
        payload = _json_info(["suggestions"])["suggestions"]
        assert payload
        families = payload["families"]
        for category, entries in families.items():
            assert category in info_cli.SUGGESTION_CATEGORY_ORDER
            assert entries
            for entry in entries:
                assert entry["explanation"]
                assert "\n" not in entry["explanation"]

        code, text = _run_info(["suggestions"])
        assert code == info_cli.EXIT_ACTION
        for category in families:
            assert category + " (" in text

    def test_suggestions_mark_every_protocol_supported_or_not(self):
        """The list is complete: unsupported protocols stay visible, flagged."""
        dialect = SQLServerDialect((16, 0, 0))
        implemented = {
            protocol.__name__
            for protocol in suggestion_protocols()
            if isinstance(dialect, protocol)
        }
        entries = [
            entry
            for family in _json_info(["suggestions"])["suggestions"]["families"].values()
            for entry in family
        ]
        listed = {entry["protocol"] for entry in entries}
        marked = {entry["protocol"] for entry in entries if entry["supported"]}
        assert listed == {protocol.__name__ for protocol in suggestion_protocols()}
        assert marked == implemented
        assert any(not entry["supported"] for entry in entries)


class TestInfoConnectionBranches:
    def test_connected_backend_reports_the_live_version(self, monkeypatch):
        class ConnectedBackend:
            instances = []

            def __init__(self, connection_config=None):
                self.config = connection_config
                self._connection = object()
                self.disconnected = False
                type(self).instances.append(self)

            def connect(self):
                pass

            def introspect_and_adapt(self):
                pass

            def get_server_version(self):
                return (15, 0, 4202)

            def disconnect(self):
                self.disconnected = True

            @property
            def dialect(self):
                return SQLServerDialect((15, 0, 4202))

        monkeypatch.setattr(info_mod, "SQLServerBackend", ConnectedBackend)
        payload = _json_info(["version", "connection", "--host", "srv1", "--database", "db"])
        assert payload["version"]["source"] == "adapted"
        assert payload["version"]["version"] == "15.0.4202"
        assert payload["connection"]["connected"] is True
        assert ConnectedBackend.instances[-1].disconnected is True

    def test_connection_failure_falls_back_to_the_simulated_dialect(self, monkeypatch):
        class RefusedBackend:
            def __init__(self, connection_config=None):
                pass

            def connect(self):
                raise ConnectionError("refused")

        monkeypatch.setattr(info_mod, "SQLServerBackend", RefusedBackend)
        payload = _json_info(["version", "connection", "--database", "db"])
        assert payload["version"] == {
            "version": "16.0.0",
            "tuple": [16, 0, 0],
            "source": "simulated",
        }
        assert payload["connection"]["connected"] is False

    def test_offline_backend_never_connects(self):
        args = _info_parser().parse_args(["info"])
        backend = info_mod.ADAPTER.open_backend(args)
        assert isinstance(backend, info_mod._OfflineBackend)
        assert backend._connection is None
        backend.introspect_and_adapt()
        assert backend.get_server_version() == ()


# ---------------------------------------------------------------------------
# query subcommand
# ---------------------------------------------------------------------------


class FakeQueryBackendBase:
    created = []
    instances = []
    executed = []
    connect_error = None
    execute_error = None
    result_factory = staticmethod(lambda sql: SimpleNamespace(data=[{"one": 1}], affected_rows=1, duration=0.01))

    def __init__(self, connection_config=None):
        self.connection_config = connection_config
        self._connection = object()
        self.disconnects = 0
        type(self).created.append(connection_config)
        type(self).instances.append(self)

    def connect(self):
        if self.connect_error is not None:
            raise self.connect_error

    def execute(self, sql):
        FakeQueryBackendBase.executed.append(sql)
        if self.execute_error is not None:
            raise self.execute_error
        return type(self).result_factory(sql)

    def disconnect(self):
        self.disconnects += 1


class FakeAsyncQueryBackend(FakeQueryBackendBase):
    async def connect(self):
        FakeQueryBackendBase.connect(self)

    async def execute(self, sql):
        return FakeQueryBackendBase.execute(self, sql)

    async def disconnect(self):
        self.disconnects += 1


def _tracking_class(base, name):
    return type(name, (base,), {"created": [], "instances": []})


@pytest.fixture(autouse=True)
def _reset_fake_state():
    FakeQueryBackendBase.executed = []


class TestQueryParserContract:
    def test_sql_positional_optional_with_file_flag(self):
        args = make_args(query_mod.create_parser, ["query", "-f", "q.sql"])
        assert args.sql is None and args.file == "q.sql"

    def test_log_level_default_info(self):
        assert make_args(query_mod.create_parser, ["query", "SELECT 1"]).log_level == "INFO"


class TestQuerySqlSourceDispatch:
    def test_invalid_log_level_raises_value_error(self):
        with pytest.raises(ValueError, match="Invalid log level"):
            query_mod.handle(
                make_args(query_mod.create_parser, ["query", "--log-level", "LOUD", "SELECT 1"])
            )

    def test_no_sql_anywhere_exits_nonzero(self, monkeypatch, capsys):
        class TtyStdin:
            def isatty(self):
                return True

        monkeypatch.setattr(sys, "stdin", TtyStdin())
        with pytest.raises(SystemExit) as exc:
            query_mod.handle(make_args(query_mod.create_parser, ["query", "--database", "db"]))
        assert exc.value.code == 1
        assert "No SQL query provided" in capsys.readouterr().err

    def test_positional_sql_executed(self, tmp_path, monkeypatch, capsys):
        cls = _tracking_class(FakeQueryBackendBase, "QPos")
        monkeypatch.setattr(query_mod, "SQLServerBackend", cls)
        query_mod.handle(
            make_args(query_mod.create_parser, ["query", "--database", "db", "SELECT 1 AS one"])
        )
        assert FakeQueryBackendBase.executed == ["SELECT 1 AS one"]
        assert json.loads(capsys.readouterr().out) == [{"one": 1}]

    def test_positional_sql_takes_precedence_over_file(self, tmp_path, monkeypatch):
        cls = _tracking_class(FakeQueryBackendBase, "QPrecedence")
        monkeypatch.setattr(query_mod, "SQLServerBackend", cls)
        sql_file = tmp_path / "from_file.sql"
        sql_file.write_text("SELECT 'file'", encoding="utf-8")
        query_mod.handle(
            make_args(
                query_mod.create_parser,
                ["query", "--database", "db", "SELECT 'positional'", "-f", str(sql_file)],
            )
        )
        assert FakeQueryBackendBase.executed == ["SELECT 'positional'"]

    def test_file_source_executed(self, tmp_path, monkeypatch):
        cls = _tracking_class(FakeQueryBackendBase, "QFile")
        monkeypatch.setattr(query_mod, "SQLServerBackend", cls)
        sql_file = tmp_path / "q.sql"
        sql_file.write_text("SELECT TOP 1 name FROM sys.objects", encoding="utf-8")
        query_mod.handle(
            make_args(query_mod.create_parser, ["query", "--database", "db", "-f", str(sql_file)])
        )
        assert FakeQueryBackendBase.executed == ["SELECT TOP 1 name FROM sys.objects"]

    def test_missing_file_exits_nonzero(self, monkeypatch, caplog, tmp_path):
        monkeypatch.setattr(query_mod, "SQLServerBackend", _tracking_class(FakeQueryBackendBase, "QMiss"))
        with pytest.raises(SystemExit) as exc:
            query_mod.handle(
                make_args(query_mod.create_parser, ["query", "--database", "db", "-f", str(tmp_path / "nope.sql")])
            )
        assert exc.value.code == 1
        assert any("File not found" in r.message for r in caplog.records)

    def test_stdin_source_executed(self, monkeypatch):
        class PipeStdin:
            def isatty(self):
                return False

            def read(self):
                return "SELECT COUNT(*) FROM sys.tables"

        monkeypatch.setattr(sys, "stdin", PipeStdin())
        monkeypatch.setattr(query_mod, "SQLServerBackend", _tracking_class(FakeQueryBackendBase, "QStdin"))
        query_mod.handle(make_args(query_mod.create_parser, ["query", "--database", "db"]))
        assert FakeQueryBackendBase.executed == ["SELECT COUNT(*) FROM sys.tables"]

    def test_empty_stdin_exits_nonzero(self, monkeypatch, capsys):
        class EmptyStdin:
            def isatty(self):
                return False

            def read(self):
                return ""

        monkeypatch.setattr(sys, "stdin", EmptyStdin())
        monkeypatch.setattr(query_mod, "SQLServerBackend", _tracking_class(FakeQueryBackendBase, "QEmpty"))
        with pytest.raises(SystemExit) as exc:
            query_mod.handle(make_args(query_mod.create_parser, ["query", "--database", "db"]))
        assert exc.value.code == 1
        assert "No SQL query provided" in capsys.readouterr().err

    def test_multiple_statements_rejected(self, monkeypatch, caplog):
        class TtyStdin:
            def isatty(self):
                return True

        monkeypatch.setattr(sys, "stdin", TtyStdin())
        monkeypatch.setattr(query_mod, "SQLServerBackend", _tracking_class(FakeQueryBackendBase, "QMulti"))
        with pytest.raises(SystemExit) as exc:
            query_mod.handle(
                make_args(query_mod.create_parser, ["query", "--database", "db", "SELECT 1; SELECT 2"])
            )
        assert exc.value.code == 1
        assert any("Multiple SQL statements" in r.message for r in caplog.records)

    def test_trailing_semicolon_single_statement_allowed(self, monkeypatch):
        monkeypatch.setattr(query_mod, "SQLServerBackend", _tracking_class(FakeQueryBackendBase, "QTerm"))
        query_mod.handle(
            make_args(query_mod.create_parser, ["query", "--database", "db", "SELECT 1;"])
        )
        assert FakeQueryBackendBase.executed == ["SELECT 1;"]


class TestQueryResultBranches:
    def test_result_without_data_writes_empty_json_array(self, monkeypatch, capsys):
        cls = _tracking_class(FakeQueryBackendBase, "QNoData")

        def no_data_result(sql):
            return SimpleNamespace(data=[], affected_rows=3, duration=0.02)

        cls.result_factory = staticmethod(no_data_result)
        monkeypatch.setattr(query_mod, "SQLServerBackend", cls)
        query_mod.handle(make_args(query_mod.create_parser, ["query", "--database", "db", "UPDATE t SET x=1"]))
        assert json.loads(capsys.readouterr().out) == []

    def test_none_result_object_handled(self, monkeypatch, capsys):
        cls = _tracking_class(FakeQueryBackendBase, "QNone")
        cls.result_factory = staticmethod(lambda sql: None)
        monkeypatch.setattr(query_mod, "SQLServerBackend", cls)
        query_mod.handle(make_args(query_mod.create_parser, ["query", "--database", "db", "USE master"]))
        assert capsys.readouterr().out == ""  # only logger output, nothing on stdout

    def test_disconnect_called_in_finally(self, monkeypatch):
        cls = _tracking_class(FakeQueryBackendBase, "QDisc")
        monkeypatch.setattr(query_mod, "SQLServerBackend", cls)
        query_mod.handle(make_args(query_mod.create_parser, ["query", "--database", "db", "SELECT 1"]))
        assert cls.instances[-1].disconnects >= 1

    def test_connection_config_resolved_from_args(self, monkeypatch):
        cls = _tracking_class(FakeQueryBackendBase, "QCfg")
        monkeypatch.setattr(query_mod, "SQLServerBackend", cls)
        argv = [
            "query", "--host", "h1", "--port", "1444", "--database", "db",
            "--username", "alice", "--encrypt",
        ]
        query_mod.handle(make_args(query_mod.create_parser, argv + ["SELECT 1"]))
        config = cls.created[-1]
        assert config.host == "h1" and config.port == 1444 and config.database == "db"
        assert config.username == "alice"


class TestQueryErrors:
    @pytest.mark.parametrize(
        ("connect_error", "execute_error"),
        [(ConnectionError("login failed"), None), (None, QueryError("invalid column")), (None, RuntimeError("boom"))],
    )
    def test_error_paths_exit_nonzero(self, monkeypatch, connect_error, execute_error):
        cls = _tracking_class(FakeQueryBackendBase, "QErr")
        cls.connect_error = connect_error
        cls.execute_error = execute_error
        monkeypatch.setattr(query_mod, "SQLServerBackend", cls)
        with pytest.raises(SystemExit) as exc:
            query_mod.handle(
                make_args(query_mod.create_parser, ["query", "--database", "db", "SELECT 1"])
            )
        assert exc.value.code != 0


class TestQueryAsync:
    def test_async_dispatch_executes_query(self, monkeypatch, capsys):
        cls = _tracking_class(FakeAsyncQueryBackend, "QAsync")
        monkeypatch.setattr(async_backend_mod, "AsyncSQLServerBackend", cls, raising=False)
        query_mod.handle(
            make_args(
                query_mod.create_parser,
                ["query", "--database", "db", "SELECT 1 AS one", "-o", "json", "--async"],
            )
        )
        assert FakeQueryBackendBase.executed == ["SELECT 1 AS one"]
        assert json.loads(capsys.readouterr().out) == [{"one": 1}]

    @pytest.mark.parametrize(
        ("connect_error", "execute_error"),
        [(ConnectionError("refused"), None), (None, QueryError("timeout"))],
    )
    def test_async_errors_exit_nonzero(self, monkeypatch, connect_error, execute_error):
        cls = _tracking_class(FakeAsyncQueryBackend, "QAsyncErr")
        cls.connect_error = connect_error
        cls.execute_error = execute_error
        monkeypatch.setattr(async_backend_mod, "AsyncSQLServerBackend", cls, raising=False)
        with pytest.raises(SystemExit) as exc:
            query_mod.handle(
                make_args(query_mod.create_parser, ["query", "--database", "db", "SELECT 1", "--async"])
            )
        assert exc.value.code != 0
