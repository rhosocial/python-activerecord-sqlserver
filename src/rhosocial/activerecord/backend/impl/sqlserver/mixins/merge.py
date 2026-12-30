# src/rhosocial/activerecord/backend/impl/sqlserver/mixins/merge.py

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError


class SQLServerMergeMixin:
    """SQL Server MERGE statement capability declaration."""

    #: The group is addressed by the capability the probe names, not by the module spelling.
    __capability_group__ = "merge_statement"
    #: The group's master gate is the probe whose name spells the group.
    __capability_gate__ = True

    def supports_merge_statement(self) -> bool:
        """SQL Server has native MERGE support since 2008."""
        return True

    def supports_merge_do_nothing(self) -> bool:
        """False: T-SQL's WHEN branches accept UPDATE/DELETE or INSERT only."""
        return False

    def supports_merge_when_not_matched_by_source(self) -> bool:
        """``WHEN NOT MATCHED BY SOURCE`` is part of T-SQL MERGE (2008+)."""
        return True

    def validate_merge_statement_gate(self, expr: object) -> bool:
        """One check: MERGE is available. Returns True or raises."""
        if not self.supports_merge_statement():
            raise UnsupportedFeatureError(self.name, "MERGE")  # type: ignore[attr-defined]
        return True
