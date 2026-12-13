# src/rhosocial/activerecord/backend/impl/sqlserver/cli/explain.py
"""explain subcommand - SQL Server adapter for the shared backend CLI.

The shared ``rhosocial.activerecord.backend.cli.explain`` owns the command,
input modes, explainability checks and exit codes. This module supplies the
SQL Server connection flags and backend factories.

The plan SQL comes from the dialect: ``SET SHOWPLAN_TEXT``/``SHOWPLAN_XML``
for an estimated plan and ``SET STATISTICS PROFILE``/``STATISTICS XML`` for an
actual one. The backend's ``execute`` recognises both wrappers; the statistics
path consumes the statement result set and returns only the plan.
"""

from __future__ import annotations

import argparse
from typing import Any

from rhosocial.activerecord.backend.cli import explain as explain_cli
from rhosocial.activerecord.backend.impl.sqlserver.backend import SQLServerBackend
from rhosocial.activerecord.backend.impl.sqlserver.backend.async_backend import (
    AsyncSQLServerBackend,
)

from .connection import add_connection_args, resolve_connection_config_from_args

__all__ = ["SQLServerExplainCliAdapter", "create_parser", "handle"]


class SQLServerExplainCliAdapter:
    """SQL Server's half of the shared explain command."""

    def add_connection_args(self, parser: argparse.ArgumentParser) -> None:
        """Add the SQL Server connection flags to *parser*."""
        add_connection_args(parser)

    def open_sync_backend(self, args: argparse.Namespace) -> Any:
        """Return an unconnected SQL Server backend for *args*."""
        return SQLServerBackend(
            connection_config=resolve_connection_config_from_args(args)
        )

    def open_async_backend(self, args: argparse.Namespace) -> Any:
        """Return an unconnected asynchronous SQL Server backend for *args*."""
        return AsyncSQLServerBackend(
            connection_config=resolve_connection_config_from_args(args)
        )


_ADAPTER = SQLServerExplainCliAdapter()


def create_parser(subparsers):
    """Register the shared ``explain`` command with the SQL Server adapter."""
    return explain_cli.register(subparsers, _ADAPTER)


def handle(args):
    """Run one ``explain`` command and translate its exit code to the shell."""
    explain_cli.run_or_exit(args, _ADAPTER)
