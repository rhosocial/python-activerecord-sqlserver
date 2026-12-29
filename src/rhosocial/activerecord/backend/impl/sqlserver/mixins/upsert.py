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

    def supports_on_conflict_clause(self) -> bool:
        """False: SQL Server has no ON CONFLICT clause; upsert is MERGE."""
        return False

    def supports_on_conflict_target(self) -> bool:
        return False

    def supports_on_conflict_do_nothing(self) -> bool:
        return False

    def supports_on_conflict_do_update(self) -> bool:
        return False

    def supports_on_conflict_update_where(self) -> bool:
        return False

    def supports_multiple_on_conflict_clauses(self) -> bool:
        return False
