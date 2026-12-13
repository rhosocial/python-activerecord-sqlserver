# src/rhosocial/activerecord/backend/impl/sqlserver/mixins/upsert.py

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError


class SQLServerUpsertMixin:
    """SQL Server upsert capability declarations."""

    #: The group's master gate is the probe whose name spells the group.
    __capability_gate__ = True

    def supports_upsert(self) -> bool:
        """SQL Server uses MERGE for upsert operations."""
        return True

    def validate_upsert_gate(self, expr: object) -> bool:
        """One check: upsert is available. Returns True or raises."""
        if not self.supports_upsert():
            raise UnsupportedFeatureError(self.name, "UPSERT")  # type: ignore[attr-defined]
        return True

    def get_upsert_syntax_type(self) -> str:
        """Return 'MERGE' for SQL Server."""
        return "MERGE"
