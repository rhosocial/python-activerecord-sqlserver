# src/rhosocial/activerecord/backend/impl/sqlserver/expression/statements/schema.py
"""SQL Server schema DDL statements."""

from typing import Optional, TYPE_CHECKING

from rhosocial.activerecord.backend.expression.bases.bases import BaseExpression

if TYPE_CHECKING:
    from ...dialect import SQLServerDialect


ALTER_SCHEMA_TRANSFER_ENTITY_TYPES = (
    "OBJECT",
    "TYPE",
    "XML SCHEMA COLLECTION",
)

__all__ = [
    "ALTER_SCHEMA_TRANSFER_ENTITY_TYPES",
    "SQLServerAlterSchemaTransferStatement",
]


class SQLServerAlterSchemaTransferStatement(BaseExpression):
    """SQL Server ``ALTER SCHEMA ... TRANSFER ...`` statement.

    Moves a securable between schemas. This is the SQL Server mechanism for
    changing an object's owning schema (there is no ``ALTER TABLE ... SET SCHEMA``).

    Examples:
        ALTER SCHEMA dbo TRANSFER sales.[Order];
        ALTER SCHEMA dbo TRANSFER TYPE::sales.PhoneNumber;
    """

    KIND_RESERVED = ("SQLServer",)

    def __init__(
        self,
        dialect: "SQLServerDialect",
        target_schema: str,
        object_name: str,
        *,
        object_schema: Optional[str] = None,
        object_type: Optional[str] = None,
    ):
        super().__init__(dialect)
        self.target_schema = target_schema
        self.object_name = object_name
        self.object_schema = object_schema
        self.object_type = object_type

    @property
    def canonical_object_type(self) -> Optional[str]:
        if self.object_type is None:
            return None
        if not isinstance(self.object_type, str):
            raise TypeError("object_type must be a string")
        candidate = self.object_type.strip().upper()
        if candidate not in ALTER_SCHEMA_TRANSFER_ENTITY_TYPES:
            raise ValueError(
                f"object_type must be one of {ALTER_SCHEMA_TRANSFER_ENTITY_TYPES}, got {self.object_type!r}"
            )
        return candidate

    def validate(self, strict: bool = True) -> None:
        if not strict:
            return
        if not isinstance(self.target_schema, str) or not self.target_schema.strip():
            raise ValueError("target_schema is required")
        if not isinstance(self.object_name, str) or not self.object_name.strip():
            raise ValueError("object_name is required")
        if self.object_schema is not None:
            if not isinstance(self.object_schema, str) or not self.object_schema.strip():
                raise ValueError("object_schema must be a non-empty string when provided")
        if self.object_type is not None:
            if not isinstance(self.object_type, str) or not self.object_type.strip():
                raise ValueError("object_type must be a non-empty string when provided")
            self.canonical_object_type

    @property
    def format_method(self) -> str:
        return "format_alter_schema_transfer_statement"
