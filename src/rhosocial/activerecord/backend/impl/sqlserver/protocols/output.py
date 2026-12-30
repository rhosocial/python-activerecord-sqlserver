# src/rhosocial/activerecord/backend/impl/sqlserver/protocols/output.py
from typing import Protocol, runtime_checkable


@runtime_checkable
class SQLServerOutputSupport(Protocol):
    def supports_output_clause(self) -> bool: ...