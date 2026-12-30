# src/rhosocial/activerecord/backend/impl/sqlserver/mixins/memory_optimized.py
"""SQL Server In-Memory OLTP (memory-optimized table) mixin.

Memory-optimized tables were introduced in SQL Server 2014. Their DDL is
expressed through ``CREATE TABLE ... WITH (...)`` table options:

    CREATE TABLE t (...) WITH (MEMORY_OPTIMIZED = ON, DURABILITY = SCHEMA_ONLY);
    CREATE TABLE t (... INDEX ix NONCLUSTERED HASH (id) WITH (BUCKET_COUNT = 100000))
        WITH (MEMORY_OPTIMIZED = ON, DURABILITY = SCHEMA_AND_DATA);

This mixin provides the support switch; the clause itself is formatted by
the dialect's ``format_create_table_statement`` path (via the typed
``SQLServerCreateTableOptions``).
"""

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

_SQL_SERVER_MEMORY_OPTIMIZED_VERSION = (12, 0, 0)


class SQLServerMemoryOptimizedMixin:
    """SQL Server In-Memory OLTP capability implementation."""

    #: The group is addressed by the capability the probe names, not by the module spelling.
    __capability_group__ = "memory_optimized_tables"
    #: The group's master gate is the probe whose name spells the group.
    __capability_gate__ = True

    def supports_memory_optimized_tables(self) -> bool:
        """Memory-optimized tables require SQL Server 2014+."""
        return self.version_at_least(_SQL_SERVER_MEMORY_OPTIMIZED_VERSION)  # type: ignore[attr-defined]

    def validate_memory_optimized_tables_gate(self, expr: object) -> bool:
        """One check: memory-optimized tables exist. Returns True or raises."""
        if not self.supports_memory_optimized_tables():
            raise UnsupportedFeatureError(
                self.name,  # type: ignore[attr-defined]
                "memory-optimized tables",
                "requires SQL Server 2014+ (In-Memory OLTP).",
            )
        return True

