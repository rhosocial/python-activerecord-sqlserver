# src/rhosocial/activerecord/backend/impl/sqlserver/cli/explain.py
"""explain subcommand - SQL Server adapter for the shared backend CLI.

The shared ``rhosocial.activerecord.backend.cli.explain`` owns the command,
input modes, explainability checks and exit codes. This module supplies the
SQL Server connection flags and backend factories. The plan SQL itself comes
from the dialect: ``SET SHOWPLAN_TEXT``/``SHOWPLAN_XML`` for an estimated plan
and ``SET STATISTICS PROFILE``/``STATISTICS XML`` for an actual one.
"""

from __future__ import annotations

import argparse
from typing import Any

from rhosocial.activerecord.backend.cli import explain as explain_cli
from rhosocial.activerecord.backend.expression.statements import (
    ExplainFormat,
    ExplainStatement,
    ExplainType,
)
from rhosocial.activerecord.backend.impl.sqlserver.backend import SQLServerBackend
from rhosocial.activerecord.backend.impl.sqlserver.backend.async_backend import (
    AsyncSQLServerBackend,
)
from rhosocial.activerecord.backend.options import ExecutionOptions
from rhosocial.activerecord.backend.schema import StatementType

from .connection import add_connection_args, resolve_connection_config_from_args

__all__ = ["SQLServerExplainCliAdapter", "create_parser", "handle"]


def _is_analyze(options) -> bool:
    return bool(options.analyze) or options.type == ExplainType.ANALYZE


class SQLServerExplainCliAdapter:
    """SQL Server's half of the shared explain command."""

    def add_connection_args(self, parser: argparse.ArgumentParser) -> None:
        """Add the SQL Server connection flags to *parser*."""
        add_connection_args(parser)

    def open_sync_backend(self, args: argparse.Namespace) -> Any:
        """Return an unconnected SQL Server backend for *args*."""
        return SQLServerBackend(connection_config=resolve_connection_config_from_args(args))

    def open_async_backend(self, args: argparse.Namespace) -> Any:
        """Return an unconnected asynchronous SQL Server backend for *args*."""
        return AsyncSQLServerBackend(connection_config=resolve_connection_config_from_args(args))

    def execute_sync(self, backend: Any, expression: Any, options: Any) -> Any:
        """Run the explain, keeping the plan of an actual execution."""
        if _is_analyze(options):
            # Validate the option set through the dialect, then execute the
            # statement itself: STATISTICS returns its rows before the plan.
            ExplainStatement(backend.dialect, expression, options).to_sql()
            statement_sql, params = expression.to_sql()
            return backend._execute_explain_actual(
                statement_sql,
                params,
                xml=options.format is ExplainFormat.XML,
            )
        sql, params = ExplainStatement(backend.dialect, expression, options).to_sql()
        return backend.execute(
            sql,
            params,
            options=ExecutionOptions(stmt_type=StatementType.EXPLAIN, process_result_set=True),
        )

    async def execute_async(self, backend: Any, expression: Any, options: Any) -> Any:
        """Run the explain, keeping the plan of an actual execution."""
        if _is_analyze(options):
            ExplainStatement(backend.dialect, expression, options).to_sql()
            statement_sql, params = expression.to_sql()
            return await backend._execute_explain_actual(
                statement_sql,
                params,
                xml=options.format is ExplainFormat.XML,
            )
        sql, params = ExplainStatement(backend.dialect, expression, options).to_sql()
        return await backend.execute(
            sql,
            params,
            options=ExecutionOptions(stmt_type=StatementType.EXPLAIN, process_result_set=True),
        )


_ADAPTER = SQLServerExplainCliAdapter()


def create_parser(subparsers):
    """Register the shared ``explain`` command with the SQL Server adapter."""
    return explain_cli.register(subparsers, _ADAPTER)


def handle(args):
    """Run one ``explain`` command and translate its exit code to the shell."""
    explain_cli.run_or_exit(args, _ADAPTER)
