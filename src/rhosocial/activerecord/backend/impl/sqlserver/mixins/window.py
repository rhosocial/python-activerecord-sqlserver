# src/rhosocial/activerecord/backend/impl/sqlserver/mixins/window.py
from .version_constants import SQL_SERVER_2012


class SQLServerWindowMixin:
    """SQL Server window function capability declarations."""

    #: No group-level master gate: each member probe answers its own question.
    __capability_gate__ = False

    def supports_window_functions(self) -> bool:
        """Window functions are supported since SQL Server 2005."""
        return True

    def supports_window_frame_clause(self) -> bool:
        """Window frame clauses are supported since SQL Server 2012."""
        return self.version_at_least(SQL_SERVER_2012)
