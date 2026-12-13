# src/rhosocial/activerecord/backend/impl/sqlserver/cli/info.py
"""SQL Server's adapter for the shared backend ``info`` command.

The section vocabulary, selection, rendering, JSON envelope and exit codes
live in :mod:`rhosocial.activerecord.backend.cli.info`. This module supplies
only what SQL Server alone answers: its connection flags, a backend factory
that stays offline unless a connection was asked for, the capability family
layout and the SQL Server-specific protocols.
"""

from __future__ import annotations

import argparse
from typing import Any, Dict, List, Tuple

from rhosocial.activerecord.backend.cli import info as info_cli
from rhosocial.activerecord.backend.dialect.protocols import (
    AdvancedGroupingSupport,
    ArraySupport,
    CTESupport,
    DataProfileIntrospectionSupport,
    DdlExtractionIntrospectionSupport,
    ExplainSupport,
    FilterClauseSupport,
    GeneratedColumnSupport,
    GraphSupport,
    ILIKESupport,
    IndexObjectSupport,
    JoinSupport,
    JSONSupport,
    LateralJoinSupport,
    LockingSupport,
    MergeSupport,
    NamespaceSupport,
    OperationalStatsIntrospectionSupport,
    OrderedSetAggregationSupport,
    QualifyClauseSupport,
    ReturningSupport,
    RoutineObjectSupport,
    SequenceObjectSupport,
    SetOperationSupport,
    StructureIntrospectionSupport,
    TableObjectSupport,
    TemporalTableSupport,
    TriggerObjectSupport,
    TruncateSupport,
    UpsertSupport,
    ViewObjectSupport,
    WindowFunctionSupport,
)
from rhosocial.activerecord.logging.defaults import get_logger

from ..backend import SQLServerBackend
from ..dialect import SQLServerDialect
from ..protocols import (
    SQLServerIdentitySupport,
    SQLServerIndexedViewSupport,
    SQLServerOutputSupport,
    SQLServerTableHintSupport,
)
from .connection import add_connection_args, add_version_arg, resolve_connection_config_from_args

logger = get_logger(__name__)

#: The version the offline dialect simulates when ``--version`` is absent
#: (SQL Server 2022).
DEFAULT_VERSION: Tuple[int, int, int] = (16, 0, 0)

#: Display family name -> capability protocol classes.
PROTOCOL_FAMILY_GROUPS: Dict[str, List[type]] = {
    "Query Features": [
        WindowFunctionSupport,
        CTESupport,
        FilterClauseSupport,
        SetOperationSupport,
        AdvancedGroupingSupport,
    ],
    "JOIN Support": [JoinSupport, LateralJoinSupport],
    "Data Types": [JSONSupport, ArraySupport],
    "DML Features": [
        ReturningSupport,
        UpsertSupport,
        MergeSupport,
        OrderedSetAggregationSupport,
    ],
    "Transaction & Locking": [LockingSupport, TemporalTableSupport],
    "Query Analysis": [ExplainSupport, GraphSupport, QualifyClauseSupport],
    "Introspection - Structure": [StructureIntrospectionSupport],
    "Introspection - Operational Stats": [OperationalStatsIntrospectionSupport],
    "Introspection - Data Profile": [DataProfileIntrospectionSupport],
    "Introspection - DDL Extraction": [DdlExtractionIntrospectionSupport],
    "DDL - Table": [TableObjectSupport, TruncateSupport, GeneratedColumnSupport],
    "DDL - View": [ViewObjectSupport],
    "DDL - Schema & Index": [NamespaceSupport, IndexObjectSupport],
    "DDL - Sequence & Trigger": [
        SequenceObjectSupport,
        TriggerObjectSupport,
        RoutineObjectSupport,
    ],
    "String Matching": [ILIKESupport],
}

#: Protocols defined by SQL Server itself. The shared command files them
#: under ``SQL Server-specific``, beside the core families above.
VENDOR_PROTOCOLS: List[type] = [
    SQLServerIndexedViewSupport,
    SQLServerIdentitySupport,
    SQLServerTableHintSupport,
    SQLServerOutputSupport,
]


def _version_tuple(text: str) -> Tuple[int, ...]:
    """Parse ``X.Y.Z`` for the simulated dialect, padding a short version."""
    parts = [int(part) for part in str(text).split(".")[:3]]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def _offline_dialect(args: argparse.Namespace) -> SQLServerDialect:
    """The dialect to describe when no server is involved."""
    requested = getattr(args, "version", None)
    version = _version_tuple(requested) if requested else DEFAULT_VERSION
    return SQLServerDialect(version=version)


class _OfflineBackend:
    """A backend-shaped view of the simulated dialect, with no connection.

    ``info`` answers without a server, but the shared command calls
    ``introspect_and_adapt()`` on whatever ``open_backend`` returns, and a real
    backend connects there. This stand-in keeps that call a no-op while
    exposing what the report reads: ``dialect``, ``config`` and an absent
    ``_connection``.
    """

    def __init__(self, dialect: Any, config: Any) -> None:
        self._dialect = dialect
        self.config = config
        self._connection = None

    @property
    def dialect(self) -> Any:
        return self._dialect

    def introspect_and_adapt(self) -> None:
        """Nothing to adapt: the dialect was built for the requested version."""

    def get_server_version(self) -> tuple:
        """No server, so there is no live version to report."""
        return ()

    def disconnect(self) -> None:
        """Nothing is connected."""


class SQLServerInfoCliAdapter:
    """The SQL Server half of the shared ``info`` command."""

    def add_connection_args(self, parser: argparse.ArgumentParser) -> None:
        """Add SQL Server's connection flags to *parser*."""
        add_connection_args(parser)

    def open_backend(self, args: argparse.Namespace) -> Any:
        """Return a connected backend, or the offline dialect view.

        A connection is attempted only when ``--database`` or
        ``--named-connection`` says which server to reach, matching the
        command's long-standing behaviour; a failed attempt falls back to the
        simulated dialect with a warning.
        """
        try:
            config = resolve_connection_config_from_args(args)
        except Exception as error:  # noqa: BLE001 -- the offline dialect still answers
            logger.warning("Could not resolve the connection configuration: %s", error)
            config = None

        wants_connection = bool(
            getattr(args, "named_connection", None) or getattr(args, "database", None)
        )
        if wants_connection and config is not None:
            try:
                backend = SQLServerBackend(connection_config=config)
                backend.connect()
                return backend
            except Exception as error:  # noqa: BLE001 -- the offline dialect still answers
                logger.warning("Could not connect to SQL Server: %s", error)
                logger.warning("Describing the simulated dialect instead.")
        return _OfflineBackend(_offline_dialect(args), config)

    def protocol_families(self) -> Dict[str, List[type]]:
        """Return the display family name -> core capability protocols."""
        return PROTOCOL_FAMILY_GROUPS

    def vendor_protocols(self) -> List[type]:
        """Return the SQL Server-specific capability protocols."""
        return VENDOR_PROTOCOLS

    def version_arg(self, parser: argparse.ArgumentParser) -> None:
        """Add the ``--version`` flag (a simulated server version)."""
        add_version_arg(parser)


#: One adapter instance serves the parser and every invocation.
ADAPTER = SQLServerInfoCliAdapter()


def create_parser(subparsers: Any) -> argparse.ArgumentParser:
    """Register the ``info`` subcommand on the CLI's *subparsers*."""
    return info_cli.register(subparsers, ADAPTER)


def handle(args: argparse.Namespace) -> None:
    """Handle one ``info`` invocation, propagating a non-zero exit code."""
    code = info_cli.run(args, ADAPTER)
    if code:
        raise SystemExit(code)


__all__ = [
    "ADAPTER",
    "DEFAULT_VERSION",
    "PROTOCOL_FAMILY_GROUPS",
    "SQLServerInfoCliAdapter",
    "VENDOR_PROTOCOLS",
    "create_parser",
    "handle",
]
