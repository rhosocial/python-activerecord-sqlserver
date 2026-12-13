# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/partition_exchange_suggestion.py
"""SQL Server's partition exchange suggestion.

SQL Server spells a partition exchange ``ALTER TABLE ... SWITCH [PARTITION n]
TO <table> [PARTITION m]``: the partition's storage moves to another,
structurally identical table without copying rows. The request carries the
source table in ``table``, the target table in ``target`` and the two partition
numbers in the plan (or ``names`` for the source).
"""

from __future__ import annotations

from ....suggestion import (
    PartitionExchangeRequest,
    PartitionExchangeSuggestion,
    PartitionProperty,
)
from ..expression.query_parts.partition import SQLServerSwitchPartitionExpression
from ._common import SQLServerPartitionSuggestionBase, _refused, _valued

__all__ = ["SQLServerPartitionExchangeSuggestionMixin"]


class SQLServerPartitionExchangeSuggestionMixin(SQLServerPartitionSuggestionBase):
    """Suggest ``ALTER TABLE ... SWITCH PARTITION`` for a partition exchange."""

    def suggest_partition_exchange(
        self, request: PartitionExchangeRequest
    ) -> PartitionExchangeSuggestion:
        plan = self._suggestion_switch(request)
        table = plan["table"]
        target_table = plan["target_table"]
        honoured = []
        reasons = {}
        if table is None:
            reasons[PartitionProperty.TABLE] = "no source table was named in the request"
        else:
            honoured.append(PartitionProperty.TABLE)
        if target_table is None:
            reasons[PartitionProperty.TARGET] = "no target table was named in the request"
        elif table is not None:
            honoured.append(PartitionProperty.TARGET)
        if request.validation is not None:
            reasons[PartitionProperty.VALIDATION] = (
                "SWITCH PARTITION moves storage and checks constraints as it goes; "
                "it has no WITH / WITHOUT VALIDATION modifier"
            )
        if not self.supports_exchange_partition():  # type: ignore[attr-defined]
            reasons[PartitionProperty.TABLE] = (
                "this server edition has no partition SWITCH support"
            )
            return _refused(
                request,
                PartitionExchangeSuggestion,
                honoured=honoured,
                reasons=reasons,
            )
        if table is None or target_table is None:
            return _refused(
                request,
                PartitionExchangeSuggestion,
                honoured=honoured,
                reasons=reasons,
            )
        operation = SQLServerSwitchPartitionExpression(
            self,
            table,
            target_table,
            source_partition=plan["source_partition"],
            target_partition=plan["target_partition"],
            schema=plan["schema"],
            target_schema=plan["target_schema"],
        )
        return _valued(
            request,
            PartitionExchangeSuggestion,
            (operation,),
            honoured=honoured,
        )
