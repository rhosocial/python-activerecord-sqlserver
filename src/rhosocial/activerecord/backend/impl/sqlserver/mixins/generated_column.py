# src/rhosocial/activerecord/backend/impl/sqlserver/mixins/generated_column.py

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError


class SQLServerGeneratedColumnMixin:
    """SQL Server computed column capability declarations."""

    #: The group's master gate is the probe whose name spells the group.
    __capability_gate__ = True

    def supports_generated_column(self) -> bool:
        """SQL Server supports computed columns."""
        return True

    def validate_generated_column_gate(self, expr: object) -> bool:
        """One check: computed columns are available. Returns True or raises."""
        if not self.supports_generated_column():
            raise UnsupportedFeatureError(self.name, "computed columns")  # type: ignore[attr-defined]
        return True

    def supports_generated_columns(self) -> bool:
        """Whether generated (computed) columns are supported."""
        return self.supports_generated_column()

    def supports_stored_generated_columns(self) -> bool:
        """SQL Server supports PERSISTED computed columns."""
        return True

    def supports_virtual_generated_columns(self) -> bool:
        """SQL Server computed columns are virtual by default."""
        return True
