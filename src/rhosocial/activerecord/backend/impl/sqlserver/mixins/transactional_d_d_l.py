# src/rhosocial/activerecord/backend/impl/sqlserver/mixins/transactional_d_d_l.py
"""Whether DDL runs inside a transaction.

The generic answer is ``False``, which is right for engines whose DDL
autocommits and cannot be rolled back. SQL Server is the other case for the
statements this library formats: ``CREATE TABLE``, ``CREATE INDEX``,
constraint changes and ``ALTER TABLE`` are ordinary statements in the user
transaction, so a migration group that fails part-way is rolled back whole
rather than left half-applied.

The group is addressed by the probe's name rather than by the module leaf:
the SQL Server group is ``sqlserver:transactional_ddl`` beside
``generic:transactional_ddl`` rather than the spelling the file would produce.
"""


class SQLServerTransactionalDDLMixin:

    #: The group is addressed by the capability the probe names, not by the module spelling.
    __capability_group__ = "transactional_ddl"
    #: The group's master gate is the probe whose name spells the group.
    __capability_gate__ = True

    def supports_transactional_ddl(self) -> bool:
        """SQL Server runs DDL inside the surrounding transaction.

        Scope: the schema statements this library formats -- ``CREATE TABLE``,
        ``CREATE INDEX``, constraint changes and ``ALTER TABLE`` -- participate
        in the user transaction, so a failed migration group rolls its schema
        changes back with the data it touched.

        Known exceptions: server-scoped statements that SQL Server refuses
        inside a transaction -- ``CREATE DATABASE``, ``DROP DATABASE``,
        ``RESTORE DATABASE`` and several ``DBCC`` commands -- are not formatted
        as transactional migration steps and must run outside a transactional
        group when a migration needs them.
        """
        return True

    def validate_transactional_ddl_gate(self, expr: object) -> bool:
        """One check: DDL participates in the surrounding transaction."""
        from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

        if not self.supports_transactional_ddl():
            raise UnsupportedFeatureError(self.name, "transactional DDL")
        return True
