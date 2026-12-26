# src/rhosocial/activerecord/backend/impl/sqlserver/mixins/index.py
"""SQL Server index capability declarations and ALTER INDEX formatting."""

from typing import Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.expression.objects import Index, Table

if TYPE_CHECKING:
    from ..expression.statements.alter_index import SQLServerAlterIndexStatement

from .version_constants import SQL_SERVER_2016


class SQLServerIndexMixin:
    """SQL Server index capability declarations."""

    #: This module aggregates index statement kinds; it answers no single question.
    __capability_kind__ = "container"

    def supports_index_if_exists(self) -> bool:
        """SQL Server supports DROP INDEX IF EXISTS (2016+)."""
        return self.version_at_least(SQL_SERVER_2016)

    def supports_partial_index(self) -> bool:
        """SQL Server supports filtered indexes (WHERE clause)."""
        return True

    def supports_functional_index(self) -> bool:
        """SQL Server supports indexes on computed columns."""
        return True

    def supports_concurrent_index(self) -> bool:
        """SQL Server supports ONLINE index creation (Enterprise feature set)."""
        return self._has_enterprise_features()  # type: ignore[attr-defined]

    def supports_fulltext_index(self) -> bool:
        """SQL Server supports FULLTEXT indexes."""
        return True

    def format_alter_index_statement(self, expr: "SQLServerAlterIndexStatement") -> Tuple[str, tuple]:
        """Format ``ALTER INDEX ...`` for SQL Server.

        SQL syntax (subset implemented as typed options):
            ALTER INDEX { index_name | ALL } ON <object>
                { REBUILD [ PARTITION = n ] [ WITH ( <rebuild_option> [ ,...n ] ) ]
                | REORGANIZE [ PARTITION = n ] [ WITH ( <reorganize_option> [ ,...n ] ) ]
                | DISABLE
                | RESUME [ WITH ( <resumable_option> [ ,...n ] ) ]
                | PAUSE
                | ABORT }

        The ``ALL`` target is emitted as the keyword, not as a quoted identifier.
        """
        expr.validate()

        action = expr.action.upper()
        if isinstance(expr.index_name, str) and expr.index_name.strip().upper() == "ALL":
            index_sql = "ALL"
        else:
            index_sql = self.qualified_object_name(Index, expr.index_name)

        if expr.schema:
            table_sql = self.qualified_object_name(Table, expr.table_name, schema_name=expr.schema)
        else:
            table_sql = self.qualified_object_name_from_dotted(Table, expr.table_name)

        parts = ["ALTER INDEX", index_sql, "ON", table_sql, action]
        if expr.partition is not None:
            parts.append(f"PARTITION = {expr.partition}")

        options = None
        if action == "REBUILD":
            options = expr.rebuild_options
        elif action == "REORGANIZE":
            options = expr.reorganize_options
        elif action == "RESUME":
            options = expr.resume_options

        if options is not None:
            items = options.to_with_items()
            if items:
                parts.append(f"WITH ({', '.join(items)})")
        return " ".join(parts), ()
