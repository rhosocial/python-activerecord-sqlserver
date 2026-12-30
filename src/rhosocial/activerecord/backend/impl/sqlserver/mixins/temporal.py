# src/rhosocial/activerecord/backend/impl/sqlserver/mixins/temporal.py
"""SQL Server temporal table capability and formatting.

Temporal tables arrived with SQL Server 2016. The two nodes this mixin formats
are the *clauses* of a temporal CREATE TABLE, not statements of their own:

    PERIOD FOR SYSTEM_TIME (SysStartTime, SysEndTime)
    WITH (SYSTEM_VERSIONING = ON [, HISTORY_TABLE = <table>])

Each is a clause, so each formatter answers with the text that goes inside the
surrounding statement and never with a statement of its own.
"""

from typing import Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

from .version_constants import SQL_SERVER_2016

if TYPE_CHECKING:
    from ..expression.query_parts.temporal import (
        SQLServerSystemVersioningClause,
        SQLServerTemporalPeriodDefinition,
    )


class SQLServerTemporalMixin:
    """SQL Server temporal table capability declaration and clause formatters."""

    #: The group is addressed by the capability the probe names, not by the module spelling.
    __capability_group__ = "temporal_tables"
    #: The group's master gate is the probe whose name spells the group.
    __capability_gate__ = True

    def supports_temporal_tables(self) -> bool:
        """SQL Server 2016+ supports temporal tables."""
        return self.version_at_least(SQL_SERVER_2016)

    def validate_temporal_tables_gate(self, expr: object) -> bool:
        """One check: temporal tables are available. Returns True or raises."""
        if not self.supports_temporal_tables():
            raise UnsupportedFeatureError(
                self.name,  # type: ignore[attr-defined]
                "temporal tables",
                "requires SQL Server 2016+",
            )
        return True

    def format_sqlserver_temporal_period_definition(
        self, expr: "SQLServerTemporalPeriodDefinition"
    ) -> Tuple[str, tuple]:
        """Format the ``PERIOD FOR SYSTEM_TIME`` clause (2016+).

        SQL Syntax:
            PERIOD FOR SYSTEM_TIME (start_column, end_column)
        """
        self.validate_temporal_tables_gate(expr)
        start = self.format_identifier(expr.start_column)  # type: ignore[attr-defined]
        end = self.format_identifier(expr.end_column)  # type: ignore[attr-defined]
        return f"PERIOD FOR SYSTEM_TIME ({start}, {end})", ()

    def format_sqlserver_system_versioning_clause(
        self, expr: "SQLServerSystemVersioningClause"
    ) -> Tuple[str, tuple]:
        """Format the ``WITH (SYSTEM_VERSIONING = ON ...)`` clause (2016+).

        SQL Syntax:
            WITH (SYSTEM_VERSIONING = ON [, HISTORY_TABLE = <table>])

        The history table formats through its own formatter, so a schema-
        qualified name keeps the namespace it was created with; a clause with no
        history table formats the bare switch, which is how the engine picks the
        default name.
        """
        self.validate_temporal_tables_gate(expr)
        sql = "WITH (SYSTEM_VERSIONING = ON"
        if expr.history_table is not None:
            sql += f", HISTORY_TABLE = {expr.history_table.to_sql()[0]}"
        sql += ")"
        return sql, ()
