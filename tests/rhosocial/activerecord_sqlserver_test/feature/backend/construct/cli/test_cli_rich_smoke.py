# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/cli/test_cli_rich_smoke.py
"""Style-only smoke tests for the rich rendering path.

``rich`` is optional, and it changes only how a command presents its answer.
What the answer *says* is asserted by the content suite, which marks itself
``no_rich``; this module is the other half of that split. It runs only where
rich is installed, drives one notable command per case (``status``,
``introspect``, ``info``), and asserts that a table/panel actually reached the
console -- box drawing, not contents. The backend is a stub and the
introspectors return fixed rows, so no server is involved.
"""

import argparse

from rhosocial.activerecord.backend.impl.sqlserver.cli import info as info_mod
from rhosocial.activerecord.backend.impl.sqlserver.cli import introspect as introspect_mod
from rhosocial.activerecord.backend.impl.sqlserver.cli import status as status_mod
from rhosocial.activerecord.backend.impl.sqlserver.introspection import (
    status_introspector as status_introspector_mod,
)
from support.rich_env import requires_rich

pytestmark = requires_rich

#: The characters a rich table or panel draws its frame with. Asserting that
#: several of them are present proves a frame reached the console; which frame,
#: and what it holds, is not this module's question.
BOX_CHARS = set("─━│┃┌┏┐┓└┗┘┛├┣┤┫┬┳┴┻┼╋╭╮╰╯┡┩╇╈")


def _boxed(text):
    return {character for character in text if character in BOX_CHARS}


class _StubBackend:
    """The lifecycle the handlers use, with the connection object truthy."""

    instances = []

    def __init__(self, connection_config=None):
        self.connection_config = connection_config
        self._connection = object()
        type(self).instances.append(self)

    def connect(self):
        pass

    def introspect_and_adapt(self):
        pass

    def disconnect(self):
        pass


class _StubIntrospector:
    def __init__(self, rows):
        self.rows = rows

    def list_tables(self, schema=None, include_system=False):
        return self.rows


class _StubStatusIntrospector:
    def __init__(self, backend):
        self.backend = backend

    def list_users(self):
        return [{"name": "dbo"}, {"name": "app_reader"}]


def _make_args(parser_factory, argv):
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command")
    parser_factory(sub)
    return parser.parse_args(argv)


def test_status_renders_a_table(capsys, monkeypatch):
    monkeypatch.setattr(status_mod, "SQLServerBackend", _StubBackend)
    monkeypatch.setattr(
        status_introspector_mod, "SQLServerStatusIntrospector", _StubStatusIntrospector
    )
    status_mod.handle(
        _make_args(status_mod.create_parser, ["status", "users", "--database", "db", "-o", "table"])
    )
    boxed = _boxed(capsys.readouterr().out)
    assert len(boxed) >= 4, f"no rich frame in the status output: {boxed}"


def test_introspect_renders_a_table(capsys, monkeypatch):
    class Backend(_StubBackend):
        def __init__(self, connection_config=None):
            super().__init__(connection_config)
            self.introspector = _StubIntrospector(
                [{"name": "orders"}, {"name": "customers"}]
            )

    monkeypatch.setattr(introspect_mod, "SQLServerBackend", Backend)
    introspect_mod.handle(
        _make_args(introspect_mod.create_parser, ["introspect", "tables", "--database", "db", "-o", "table"])
    )
    boxed = _boxed(capsys.readouterr().out)
    assert len(boxed) >= 4, f"no rich frame in the introspect output: {boxed}"


def test_info_renders_a_panel(capsys):
    """``info`` renders styled lines rather than a frame; the console still proves it.

    ``_display_info_rich`` prints through ``Console(force_terminal=True)``, so
    an SGR escape in the captured bytes is the observable signal that the rich
    path ran, with no claim about the words around it.
    """
    info_mod.handle(_make_args(info_mod.create_parser, ["info", "-o", "table"]))
    assert "\x1b[" in capsys.readouterr().out
