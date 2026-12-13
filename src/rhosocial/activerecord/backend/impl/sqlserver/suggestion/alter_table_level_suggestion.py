# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/alter_table_level_suggestion.py
"""SQL Server's per-operation table-level ALTER suggestions.

Three intents address the table itself:

* partition -- SQL Server maintains partitions through its partition API
  (functions and schemes), not through an ``ALTER TABLE`` column expression,
  so a partition change is refused here and pointed at that API;
* table options -- T-SQL has no portable ``ALTER TABLE ... SET (...)` for the
  option groups a declaration carries, so the change is refused;
* rename table -- ``EXEC sp_rename N'<schema>.<table>', N'<new>', N'OBJECT'``.
"""

from __future__ import annotations

from ....suggestion import (
    AlterPartitionRequest,
    AlterPartitionSuggestion,
    AlterRenameTableRequest,
    AlterRenameTableSuggestion,
    AlterStep,
    AlterStepRole,
    AlterTableOptionsRequest,
    AlterTableOptionsSuggestion,
    ChangePointFallback,
)
from ..expression.statements.rename import SQLServerRenameObjectStatement
from ._alter_common import SQLServerAlterSuggestionBase

__all__ = ["SQLServerAlterTableLevelSuggestionMixin"]


class SQLServerAlterTableLevelSuggestionMixin(SQLServerAlterSuggestionBase):
    """Answer the partition, table-option and rename intents."""

    def suggest_alter_partition(self, request: AlterPartitionRequest) -> AlterPartitionSuggestion:
        """Refuse in-place partition changes and point at the partition API."""
        value_class = AlterPartitionSuggestion
        _, refusal = self._table(request, value_class)
        if refusal is not None:
            return refusal
        if not self.supports_table_partitioning():
            reason = "this SQL Server edition has no table partitioning"
        else:
            reason = (
                "SQL Server partition changes are maintenance operations, not "
                "ALTER TABLE column expressions; plan them through the partition API"
            )
        return self._refused(
            request, value_class, reason, fallbacks=(ChangePointFallback.MIGRATION,)
        )

    def suggest_alter_table_options(
        self, request: AlterTableOptionsRequest
    ) -> AlterTableOptionsSuggestion:
        """Refuse table-option changes: T-SQL has no portable ALTER spelling."""
        value_class = AlterTableOptionsSuggestion
        _, refusal = self._table(request, value_class)
        if refusal is not None:
            return refusal
        return self._refused(
            request,
            value_class,
            "SQL Server table options have no portable ALTER expression",
            fallbacks=(ChangePointFallback.OTHER_CLAUSE,),
        )

    def suggest_alter_rename_table(
        self, request: AlterRenameTableRequest
    ) -> AlterRenameTableSuggestion:
        """Rename the table through ``sp_rename``."""
        value_class = AlterRenameTableSuggestion
        table, refusal = self._table(request, value_class)
        if refusal is not None:
            return refusal
        step = AlterStep(
            AlterStepRole.RENAME_TABLE,
            SQLServerRenameObjectStatement(
                self,
                f"{table.schema_name or 'dbo'}.{table.name}",
                request.new_name,
                "OBJECT",
            ),
            target=request.new_name,
        )
        return self._valued(request, value_class, (step,))
