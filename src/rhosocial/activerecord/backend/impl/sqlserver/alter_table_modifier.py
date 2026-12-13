# src/rhosocial/activerecord/backend/impl/sqlserver/alter_table_modifier.py
"""SQL Server ALTER TABLE column IF EXISTS handling.

Kept as a sibling module of ``dialect.py`` (like ``collation.py``) to avoid
the circular import triggered by the eager ``mixins/__init__.py`` chain
(``mixins/backend_mixin`` -> ``dialect``).
"""

from typing import Tuple

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression.statements import (
    AddColumnAction,
    AlterColumnAction,
    DropColumnAction,
    DropTableConstraintAction,
    operation_spelling,
)

from .expression.operators.alter_column import SQLServerAlterColumn


_SQL_SERVER_SPARSE_COLUMN_VERSION = (10, 0, 0)
_SQL_SERVER_MASKED_COLUMN_VERSION = (13, 0, 0)
_SQL_SERVER_IF_EXISTS_VERSION = (13, 0, 0)


class SQLServerAlterColumnModifierMixin:
    """SQL Server ALTER TABLE column modifiers.

    SQL Server supports ``DROP COLUMN IF EXISTS`` and
    ``DROP CONSTRAINT IF EXISTS`` since 2016, but **not**
    ``ADD COLUMN IF NOT EXISTS``. Applications opt in via
    ``if_exists`` / ``if_not_exists``; ``None`` (default) renders the
    plain form.
    """

    #: This module aggregates statement kinds; it answers no single question.
    __capability_kind__ = "container"

    def supports_add_column_if_not_exists(self) -> bool:
        """SQL Server does not support ``ADD COLUMN IF NOT EXISTS``."""
        return False

    def supports_drop_column_if_exists(self) -> bool:
        """``DROP COLUMN IF EXISTS`` is supported since SQL Server 2016.

        The ``ALTER TABLE`` reference documents the ``IF EXISTS`` argument as
        applying to "the column or constraint" from SQL Server 2016 (13.x)
        onwards, and its ``DROP ... COLUMN [ IF EXISTS ]`` grammar carries the
        clause. Earlier releases have no ``IF EXISTS`` on ``DROP COLUMN``, so
        this answers ``False`` below the 2016 floor.
        """
        return self.version_at_least(_SQL_SERVER_IF_EXISTS_VERSION)  # type: ignore[attr-defined]

    def supports_drop_constraint_if_exists(self) -> bool:
        """``DROP CONSTRAINT IF EXISTS`` is supported since SQL Server 2016.

        Measured on 2019 (RTM-CU32-GDR, 15.0.4465.1)::

            ALTER TABLE dbo.probe_t DROP CONSTRAINT IF EXISTS does_not_exist
            -> accepted, silent no-op (no result set, no error)

        so ``IF EXISTS`` is what makes dropping a constraint idempotent on
        this backend — the plain form is *not* a no-op, it raises
        ``'does_not_exist' is not a constraint. (3728)`` followed by
        ``Could not drop constraint. See previous errors. (3727)``.
        Catching that error pair instead of spelling ``IF EXISTS`` would also
        break on MySQL, which has no ``DROP CONSTRAINT IF EXISTS`` at all.

        The same ``IF EXISTS`` argument covers constraints from SQL Server
        2016 onwards, so this answers ``False`` below the 2016 floor.
        """
        return self.version_at_least(_SQL_SERVER_IF_EXISTS_VERSION)  # type: ignore[attr-defined]

    def format_add_column_action(self, expr: AddColumnAction) -> Tuple[str, tuple]:
        if expr.if_not_exists is True:
            raise UnsupportedFeatureError(
                self.name,
                "ADD COLUMN IF NOT EXISTS",
                suggestion="SQL Server does not support ADD COLUMN IF NOT EXISTS. "
                           "Pre-check sys.columns / information_schema.COLUMNS.",
            )
        column_sql, column_params = self.format_column_definition(expr.column)
        # SQL Server ALTER TABLE ... ADD takes the column without a COLUMN literal.
        return f"ADD {column_sql}", column_params

    def format_drop_column_action(self, expr: DropColumnAction) -> Tuple[str, tuple]:
        name = self.format_identifier(expr.column_name)
        if expr.if_exists is True:
            if not self.supports_drop_column_if_exists():
                raise UnsupportedFeatureError(
                    self.name,
                    "DROP COLUMN IF EXISTS",
                    suggestion="requires SQL Server 2016+. Use the plain "
                               "DROP COLUMN after checking the column exists.",
                )
            return f"DROP COLUMN IF EXISTS {name}", ()
        return f"DROP COLUMN {name}", ()

    def format_drop_table_constraint_action(
        self, expr: DropTableConstraintAction
    ) -> Tuple[str, tuple]:
        """Format ``ALTER TABLE ... DROP CONSTRAINT`` for T-SQL.

        T-SQL addresses a constraint by its name -- ``DROP CONSTRAINT
        [IF EXISTS] <name>`` -- and has no ``DROP PRIMARY KEY`` / ``DROP
        UNIQUE (<cols>)`` / ``DROP FOREIGN KEY (<cols>)`` form. Core's
        :meth:`_resolve_drop_constraint_address` decides the address once -- it
        also refuses an ambiguous address (a declaration that names a different
        constraint than ``constraint_name``, or that has no name at all while a
        name is given). This formatter then requires that answer to be
        ``"name"``; anything else cannot be spelled here.
        """
        address = self._resolve_drop_constraint_address(expr)
        if address != "name":
            raise NotImplementedError(
                f"{self.name} can only render DROP CONSTRAINT by name; "
                f"the action resolved to a {address!r} address."
            )
        name = self.format_identifier(expr.constraint_name)
        if expr.if_exists is True:
            if not self.supports_drop_constraint_if_exists():
                raise UnsupportedFeatureError(
                    self.name,
                    "DROP CONSTRAINT IF EXISTS",
                    suggestion="requires SQL Server 2016+. Use the plain "
                               "DROP CONSTRAINT after checking the constraint exists.",
                )
            result = f"DROP CONSTRAINT IF EXISTS {name}"
        else:
            result = f"DROP CONSTRAINT {name}"
        if expr.cascade:
            result += " CASCADE"
        return result, ()

    def format_alter_column_action(self, expr: AlterColumnAction) -> Tuple[str, tuple]:
        """Dispatch an ALTER COLUMN action to a SQL Server-specific formatter.

        SQL Server re-specifies the full column rather than applying the
        standard SET/DROP subclauses. The ``operation`` value selects the
        variant:

        - ``SET DATA TYPE`` (or a typed ``data_type`` field) renders the
          T-SQL ``ALTER COLUMN col type [COLLATE ...] [NULL | NOT NULL] [SPARSE]``
          form via ``format_alter_column_type_action``.
        - ``ADD MASKED`` renders dynamic data masking via
          ``format_add_masked_action``.
        - ``DROP MASKED`` renders ``format_drop_masked_action``.
        """
        op_str = operation_spelling(expr.operation)

        if isinstance(expr, SQLServerAlterColumn):
            if op_str == "ADD MASKED" or expr.masked_function is not None:
                return self.format_add_masked_action(expr)
            if op_str == "DROP MASKED" or expr.drop_masked:
                return self.format_drop_masked_action(expr)
            if op_str == "SET DATA TYPE" or expr.data_type is not None:
                return self.format_alter_column_type_action(expr)
        elif op_str == "SET DATA TYPE":
            return self.format_alter_column_type_action(expr)

        raise UnsupportedFeatureError(
            self.name,
            f"ALTER COLUMN {op_str}",
            "SQL Server requires re-specifying the full column. Use "
            "operation='SET DATA TYPE' with a SQLServerAlterColumn to add "
            "NULL/NOT NULL, COLLATE, SPARSE, or MASKED.",
        )

    def format_alter_column_type_action(self, expr: AlterColumnAction) -> Tuple[str, tuple]:
        """Format a T-SQL ALTER COLUMN type change.

        SQL Syntax:
            ALTER COLUMN column data_type [COLLATE collation]
            [NULL | NOT NULL] [SPARSE]

        The data type comes from the typed ``data_type`` field or the
        action's ``new_value``. ``not_null``, ``collate``, and ``sparse``
        are typed fields on ``SQLServerAlterColumn``.
        """
        if isinstance(expr, SQLServerAlterColumn):
            data_type = expr.data_type or expr.new_value
            collate = expr.collate
            not_null = expr.not_null
            nullable = expr.nullable
            sparse = expr.sparse
        else:
            data_type = expr.new_value
            collate = None
            not_null = False
            nullable = False
            sparse = False
        if data_type is None:
            raise ValueError("data type is required for ALTER COLUMN")

        from rhosocial.activerecord.backend.expression.types import DataType

        type_sql, _ = DataType.as_type(self, data_type).to_sql()
        parts = [
            "ALTER COLUMN",
            self.format_identifier(expr.column_name),
            type_sql,
        ]

        if collate:
            parts.append(f"COLLATE {collate}")

        if not_null or nullable:
            parts.append("NOT NULL" if not_null else "NULL")

        if sparse:
            if self.version < _SQL_SERVER_SPARSE_COLUMN_VERSION:  # type: ignore[attr-defined]
                raise UnsupportedFeatureError(
                    self.name,
                    "SPARSE column",
                    suggestion="requires SQL Server 2008+.",
                )
            parts.append("SPARSE")

        return " ".join(parts), ()

    def format_add_masked_action(self, expr: SQLServerAlterColumn) -> Tuple[str, tuple]:
        """Format ALTER COLUMN ... ADD MASKED (dynamic data masking, 2016+).

        SQL Syntax:
            ALTER COLUMN column ADD MASKED WITH (FUNCTION = 'mask_function')

        The mask function is carried in the typed ``masked_function`` field
        or the action's ``new_value``.
        """
        if self.version < _SQL_SERVER_MASKED_COLUMN_VERSION:  # type: ignore[attr-defined]
            raise UnsupportedFeatureError(
                self.name,
                "ADD MASKED (dynamic data masking)",
                suggestion="requires SQL Server 2016+.",
            )

        function = expr.masked_function or expr.new_value
        if function is None:
            raise ValueError("masked_function is required for ADD MASKED")

        escaped = str(function).replace("'", "''")
        return (
            f"ALTER COLUMN {self.format_identifier(expr.column_name)} "
            f"ADD MASKED WITH (FUNCTION = '{escaped}')",
            (),
        )

    def format_drop_masked_action(self, expr: SQLServerAlterColumn) -> Tuple[str, tuple]:
        """Format ALTER COLUMN ... DROP MASKED (dynamic data masking, 2016+).

        SQL Syntax:
            ALTER COLUMN column DROP MASKED
        """
        if self.version < _SQL_SERVER_MASKED_COLUMN_VERSION:  # type: ignore[attr-defined]
            raise UnsupportedFeatureError(
                self.name,
                "DROP MASKED (dynamic data masking)",
                suggestion="requires SQL Server 2016+.",
            )

        return (
            f"ALTER COLUMN {self.format_identifier(expr.column_name)} DROP MASKED",
            (),
        )