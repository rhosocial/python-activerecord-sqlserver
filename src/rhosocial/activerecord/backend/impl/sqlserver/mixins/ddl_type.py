# src/rhosocial/activerecord/backend/impl/sqlserver/mixins/ddl_type.py
"""SQL Server schema-level user-defined TYPE capabilities and formatting."""

from __future__ import annotations

from typing import (
    Any,
    List,
    Optional,
    Protocol,
    Tuple,
    Type as TypingType,
    Union,
    TYPE_CHECKING,
    runtime_checkable,
)

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.dialect.mixins.user_defined_type import UserDefinedTypeMixin
from rhosocial.activerecord.backend.expression.bases import ToSQLProtocol
from rhosocial.activerecord.backend.expression.objects import Index, Type
from rhosocial.activerecord.backend.expression.statements import (
    ColumnCheckConstraint,
    ColumnDefaultConstraint,
    ColumnNullableConstraint,
    ColumnNotNullConstraint,
    ColumnPrimaryKeyConstraint,
    ColumnUniqueConstraint,
    ColumnDefinition,
    IndexDefinition,
    TableCheckConstraint,
    TableConstraint,
    TablePrimaryKeyConstraint,
    TableUniqueConstraint,
)
from rhosocial.activerecord.backend.expression.statements import (
    AlterTypeStatement,
    CreateTypeStatement,
    DropTypeStatement,
    TypeAlterAction,
    TypeDefinition,
)
from .version_constants import (
    SQL_SERVER_2005,
    SQL_SERVER_2008,
    SQL_SERVER_2016,
    SQL_SERVER_2017,
    SQL_SERVER_2019,
)
from ..expression.statements.ddl.type import (
    SQLServerAliasTypeDefinition,
    SQLServerClrTypeDefinition,
    SQLServerDropTypeExpression,
    SQLServerRenameTypeStatement,
    SQLServerTableTypeDefinition,
)


@runtime_checkable
class _Valued(Protocol):
    """A value that carries its spelling in ``value`` (an enum-like)."""

    value: Any


class SQLServerTypeDDLMixin(UserDefinedTypeMixin):
    """SQL Server user-defined TYPE DDL support."""

    #: This module aggregates statement kinds; it answers no single question.
    __capability_kind__ = "container"

    if TYPE_CHECKING:
        name: str
        _version: Optional[Tuple[int, int, int]]
        deployment_target: str

        def format_column_definition(self, expr: ColumnDefinition) -> Tuple[str, tuple]: ...

        def format_table_constraint(self, expr: TableConstraint) -> Tuple[str, tuple]: ...

        def render_column_definition(
            self,
            column: ColumnDefinition,
            *,
            memory_optimized: bool = False,
        ) -> Tuple[str, tuple]: ...

        def render_table_constraint(
            self,
            constraint: TableConstraint,
            *,
            memory_optimized: bool = False,
        ) -> Tuple[str, tuple]: ...

        def supports_memory_optimized_tables(self) -> bool:
            ...

    _SQLSERVER_TYPE_DEFINITIONS = (
        SQLServerAliasTypeDefinition,
        SQLServerTableTypeDefinition,
        SQLServerClrTypeDefinition,
    )

    def _version_at_least(self, minimum: Tuple[int, int, int]) -> bool:
        version = self.version_or_none
        return version is not None and tuple(version) >= minimum

    def _is_sqlserver_deployment_target(self) -> bool:
        target = self.deployment_target
        if target is None:
            return False
        if isinstance(target, _Valued):
            target = target.value
        normalized = "_".join(str(target).strip().lower().replace("-", " ").split())
        return normalized in {
            "sqlserver",
            "sql_server",
            "microsoft_sql_server",
            "sqlserver_linux",
            "sql_server_linux",
            "microsoft_sql_server_linux",
            "azure_sql_managed_instance",
            "azure_sql_mi",
            "sql_managed_instance",
            "on_premises",
            "sqlserver_on_premises",
            "on_premises_sql_server",
            "box",
        }

    def supports_type_objects(self) -> bool:
        return self._version_at_least(SQL_SERVER_2005)

    def supports_create_type(self) -> bool:
        return self.supports_type_objects()

    def supports_alter_type(self) -> bool:
        return False

    def supports_drop_type(self) -> bool:
        return self.supports_type_objects()

    def _definition_is_supported(self, definition_type: TypingType[TypeDefinition]) -> bool:
        try:
            if issubclass(definition_type, SQLServerAliasTypeDefinition):
                return self.supports_type_objects()
            if issubclass(definition_type, SQLServerTableTypeDefinition):
                return self._version_at_least(SQL_SERVER_2008)
            if issubclass(definition_type, SQLServerClrTypeDefinition):
                return self.supports_type_objects() and self._is_sqlserver_deployment_target()
        except TypeError:
            return False
        return False

    def supported_type_definitions(self) -> Tuple[TypingType[TypeDefinition], ...]:
        return tuple(
            definition
            for definition in self._SQLSERVER_TYPE_DEFINITIONS
            if self._definition_is_supported(definition)
        )

    def supports_create_type_if_not_exists(self) -> bool:
        return False

    def supports_create_type_or_replace(self) -> bool:
        return False

    def supports_alter_type_if_exists(self) -> bool:
        return False

    def supports_drop_type_if_exists(self) -> bool:
        return self._version_at_least(SQL_SERVER_2016)

    def supports_drop_type_cascade(self) -> bool:
        return False

    def supports_drop_type_restrict(self) -> bool:
        return False

    def supports_clr_type_definition(self) -> bool:
        return self.supports_type_objects() and self._is_sqlserver_deployment_target()

    def supports_clr_user_defined_type(self) -> bool:
        return self.supports_clr_type_definition()

    def supports_memory_optimized_table_types(self) -> bool:
        return bool(self.supports_memory_optimized_tables())

    def supports_rename_type(self) -> bool:
        return self._version_at_least(SQL_SERVER_2005)

    def _type_object_name(
        self,
        type_name: str,
        schema_name: Optional[str] = None,
    ) -> str:
        """The qualified SQL name of a user-defined TYPE.

        ``sp_rename`` names the type as text -- its first argument is a string
        literal -- so this is the one place a TYPE name still arrives as a name
        plus a separate schema. The name is built as a :class:`Type` object and
        rendered through the shared qualified-name entry point rather than
        joined here.

        A ``.`` inside ``type_name`` is part of the identifier, not a
        namespace separator: SQL Server allows dots in an object name as long
        as the name is delimited, which is exactly what bracketing does.

        Raises:
            TypeError: ``schema_name`` is present and is not a string.
            ValueError: Either part is present and empty.
        """
        if not isinstance(type_name, str) or not type_name.strip():
            raise ValueError("type_name must be a non-empty string")
        if schema_name is not None:
            if not isinstance(schema_name, str):
                raise TypeError("schema_name must be a string or None")
            if not schema_name.strip():
                raise ValueError("schema_name must contain a non-empty identifier")
        return self.qualified_object_name(Type, type_name, schema_name=schema_name)

    @staticmethod
    def _format_nstring(value: str) -> str:
        """*value* as a national-character SQL string literal.

        ``sp_rename`` takes its arguments as literals, so its arguments are text
        by definition rather than by caller intent.

        Raises:
            TypeError: ``value`` is not a string. Anything else would reach
                ``str.replace`` or render as a literal of the wrong sort.
        """
        if not isinstance(value, str):
            raise TypeError("sp_rename arguments must be strings")
        return f"N'{value.replace(chr(39), chr(39) * 2)}'"

    def _format_table_type_column(
        self,
        column: ColumnDefinition,
        memory_optimized: bool,
    ) -> Tuple[str, tuple]:
        """Render one column of a table TYPE.

        Raises:
            TypeError: ``column`` is not a ColumnDefinition. The definition is
                built from a declared list rather than named one at a time, so a
                wrong kind here would render as a well-formed column.
        """
        if not isinstance(column, ColumnDefinition):
            raise TypeError("table TYPE columns must be ColumnDefinition instances")
        if column.comment is not None:
            raise UnsupportedFeatureError(
                self.name,
                "TYPE table column comment",
                "SQL Server table TYPE definitions do not support inline column comments.",
            )
        if column.generated_expression is not None:
            raise UnsupportedFeatureError(
                self.name,
                "TYPE table computed column",
                "Use a SQL Server-specific computed-column expression for table TYPEs.",
            )
        from ..expression.column_types.column import SQLServerColumnDefinition

        if isinstance(column, SQLServerColumnDefinition) and (
            column.sparse or column.rowguidcol
        ):
            raise UnsupportedFeatureError(
                self.name,
                "TYPE table column storage attribute",
                "SPARSE and ROWGUIDCOL are not supported in table TYPE definitions.",
            )
        allowed = {
            ColumnPrimaryKeyConstraint,
            ColumnNotNullConstraint,
            ColumnNullableConstraint,
            ColumnDefaultConstraint,
        }
        if not memory_optimized or self._version_at_least(SQL_SERVER_2016):
            allowed.update({
                ColumnUniqueConstraint,
                ColumnCheckConstraint,
            })
        for constraint in column.constraints:
            branch = constraint.branch
            if memory_optimized and type(branch) not in allowed:
                if type(branch) in {ColumnUniqueConstraint, ColumnCheckConstraint}:
                    raise UnsupportedFeatureError(
                        self.name,
                        f"memory-optimized TYPE table column constraint {type(branch).__name__}",
                        "requires SQL Server 2016+.",
                    )
                raise UnsupportedFeatureError(
                    self.name,
                    f"memory-optimized TYPE table column constraint {type(branch).__name__}",
                    "SQL Server memory-optimized table TYPEs allow only key constraints and DEFAULT.",
                )
            if type(branch) not in allowed:
                raise UnsupportedFeatureError(
                    self.name,
                    f"TYPE table column constraint {type(branch).__name__}",
                )
        return self.render_column_definition(
            column,
            memory_optimized=memory_optimized,
        )

    def _format_table_type_constraint(
        self,
        constraint: TableConstraint,
        memory_optimized: bool,
    ) -> Tuple[str, tuple]:
        """Render one constraint of a table TYPE.

        Raises:
            TypeError: ``constraint`` is not a TableConstraint.
        """
        if not isinstance(constraint, TableConstraint):
            raise TypeError("table TYPE constraints must be TableConstraint instances")
        branch = constraint.branch
        if memory_optimized:
            if type(branch) in {
                TableUniqueConstraint,
                TableCheckConstraint,
            } and not self._version_at_least(SQL_SERVER_2016):
                raise UnsupportedFeatureError(
                    self.name,
                    f"memory-optimized TYPE table constraint {type(branch).__name__}",
                    "requires SQL Server 2016+.",
                )
            if type(branch) not in {
                TablePrimaryKeyConstraint,
                TableUniqueConstraint,
                TableCheckConstraint,
            }:
                raise UnsupportedFeatureError(
                    self.name,
                    f"memory-optimized TYPE table constraint {type(branch).__name__}",
                    "SQL Server memory-optimized table TYPEs allow only key constraints and CHECK.",
                )
        supported_branches = {
            TablePrimaryKeyConstraint,
            TableUniqueConstraint,
            TableCheckConstraint,
        }
        if type(branch) not in supported_branches:
            raise UnsupportedFeatureError(
                self.name,
                f"TYPE table constraint {type(branch).__name__}",
            )
        if type(branch) in {TablePrimaryKeyConstraint, TableUniqueConstraint}:
            if not branch.columns:
                raise ValueError("table TYPE key constraint requires columns")
        # The enforcement / deferrability options are two-spelling pairs on the
        # node now: their defaults are ``False``, not ``None``, so an
        # ``is not None`` test would refuse every constraint. Only an
        # explicitly requested spelling is refused, and it is named.
        if constraint.deferrable or constraint.not_deferrable:
            spelling = "DEFERRABLE" if constraint.deferrable else "NOT DEFERRABLE"
            raise UnsupportedFeatureError(
                self.name,
                f"TYPE table constraint option {spelling}",
            )
        if constraint.initially_deferred or constraint.initially_immediate:
            spelling = (
                "INITIALLY DEFERRED"
                if constraint.initially_deferred
                else "INITIALLY IMMEDIATE"
            )
            raise UnsupportedFeatureError(
                self.name,
                f"TYPE table constraint option {spelling}",
            )
        if constraint.enforced or constraint.not_enforced:
            spelling = "ENFORCED" if constraint.enforced else "NOT ENFORCED"
            raise UnsupportedFeatureError(
                self.name,
                f"TYPE table constraint option {spelling}",
            )
        if constraint.validation is not None:
            raise UnsupportedFeatureError(
                self.name,
                "TYPE table constraint option validation",
            )
        sql, params = self.render_table_constraint(
            constraint,
            memory_optimized=memory_optimized,
        )
        if not sql:
            raise ValueError("table TYPE constraint did not render SQL")
        return sql, tuple(params)

    def _format_table_type_index(
        self,
        index: IndexDefinition,
        memory_optimized: bool,
    ) -> Tuple[str, tuple]:
        """Render one index of a table TYPE.

        Raises:
            TypeError: ``index`` is not an IndexDefinition.
        """
        if not isinstance(index, IndexDefinition):
            raise TypeError("table TYPE indexes must be IndexDefinition instances")
        if not isinstance(index.name, str) or not index.name.strip():
            raise ValueError("table TYPE index name must be a non-empty string")
        if not index.columns:
            raise ValueError("table TYPE index requires at least one column")
        unsupported_values = (
            ("partial_condition", index.partial_condition),
            ("if_not_exists", index.if_not_exists),
            ("tablespace", index.tablespace),
            ("if_exists", index.if_exists),
            ("concurrent", index.concurrent),
        )
        for field_name, value in unsupported_values:
            if value:
                raise UnsupportedFeatureError(
                    self.name,
                    f"TYPE table index option {field_name}",
                )
        from ..expression.objects.index import SQLServerIndexDefinition

        sqlserver_index = index if isinstance(index, SQLServerIndexDefinition) else None
        hash_index = bool(sqlserver_index and sqlserver_index.hash_index)
        bucket_count = sqlserver_index.bucket_count if sqlserver_index is not None else None
        if bucket_count is not None:
            if isinstance(bucket_count, bool) or not isinstance(bucket_count, int):
                raise TypeError("bucket_count must be an integer")
            if bucket_count <= 0 or bucket_count > 1_073_741_824:
                raise ValueError("bucket_count must be between 1 and 1073741824")
        if bucket_count is not None and not hash_index:
            raise UnsupportedFeatureError(
                self.name,
                "TYPE table index bucket_count",
                "bucket_count is valid only for a HASH index.",
            )
        if hash_index:
            if not memory_optimized:
                raise UnsupportedFeatureError(
                    self.name,
                    "TYPE table HASH index",
                    "HASH indexes require a memory-optimized table TYPE.",
                )
            if not self.supports_memory_optimized_table_types():
                raise UnsupportedFeatureError(
                    self.name,
                    "TYPE table HASH index",
                    "requires SQL Server 2014+.",
                )
            if bucket_count is None:
                raise ValueError("bucket_count is required for a HASH index")
        index_type = index.type
        if index_type is not None:
            if not isinstance(index_type, str):
                raise TypeError("index type must be a string or None")
            index_type = index_type.upper()
            if index_type not in {"CLUSTERED", "NONCLUSTERED"}:
                raise UnsupportedFeatureError(
                    self.name,
                    f"TYPE table index type {index_type}",
                )
            if memory_optimized and index_type == "CLUSTERED":
                raise UnsupportedFeatureError(
                    self.name,
                    "TYPE table CLUSTERED index",
                    "memory-optimized table TYPE indexes cannot be clustered.",
                )
        column_parts: List[str] = []
        params: List[Any] = []
        for column in index.columns:
            if isinstance(column, ToSQLProtocol):
                column_sql, column_params = column.to_sql()
                column_parts.append(column_sql)
                params.extend(column_params)
            elif isinstance(column, str):
                column_parts.append(self.format_identifier(column))
            else:
                raise TypeError("table TYPE index columns must be strings or expressions")
        parts: List[str] = []
        if index.unique:
            parts.append("UNIQUE")
        parts.extend(("INDEX", self.qualified_object_name(Index, index.name)))
        if hash_index:
            parts.append("NONCLUSTERED HASH")
        elif index_type:
            parts.append(index_type)
        elif memory_optimized:
            parts.append("NONCLUSTERED")
        parts.append(f"({', '.join(column_parts)})")
        include_columns = index.include_columns
        if memory_optimized and include_columns and not self._version_at_least(SQL_SERVER_2019):
            raise UnsupportedFeatureError(
                self.name,
                "TYPE table index INCLUDE columns",
                "requires SQL Server 2019+.",
            )
        if hash_index and include_columns:
            raise UnsupportedFeatureError(
                self.name,
                "TYPE HASH index INCLUDE columns",
                "HASH indexes cannot use INCLUDE.",
            )
        if include_columns:
            included = []
            for column in include_columns:
                if not isinstance(column, str):
                    raise TypeError("INCLUDE columns must be strings")
                included.append(self.format_identifier(column))
            parts.append(f"INCLUDE ({', '.join(included)})")
        if hash_index:
            parts.append(f"WITH (BUCKET_COUNT = {bucket_count})")
        return " ".join(parts), tuple(params)

    def _format_table_type_definition(
        self,
        expr: SQLServerTableTypeDefinition,
    ) -> Tuple[str, tuple]:
        if expr.memory_optimized and not self.supports_memory_optimized_table_types():
            raise UnsupportedFeatureError(
                self.name,
                "memory-optimized TYPE table",
                "requires SQL Server 2014+.",
            )
        parts: List[str] = []
        params: List[Any] = []
        # `constraints` and `table_constraints` are two spellings of one list;
        # only the one the caller passed owns its attribute, so read the merged
        # accessor rather than either slot.
        constraint_definitions = expr.constraint_definitions
        for column in expr.columns:
            column_sql, column_params = self._format_table_type_column(
                column,
                expr.memory_optimized,
            )
            parts.append(column_sql)
            params.extend(column_params)
        for constraint in constraint_definitions:
            constraint_sql, constraint_params = self._format_table_type_constraint(
                constraint,
                expr.memory_optimized,
            )
            parts.append(constraint_sql)
            params.extend(constraint_params)
        for index in expr.indexes:
            index_sql, index_params = self._format_table_type_index(
                index,
                expr.memory_optimized,
            )
            parts.append(index_sql)
            params.extend(index_params)
        if expr.memory_optimized and not self._version_at_least(SQL_SERVER_2017):
            key_constraint_count = sum(
                type(constraint.branch)
                in {ColumnPrimaryKeyConstraint, ColumnUniqueConstraint}
                for column in expr.columns
                for constraint in column.constraints
            ) + sum(
                type(constraint.branch)
                in {TablePrimaryKeyConstraint, TableUniqueConstraint}
                for constraint in constraint_definitions
            )
            if len(expr.indexes) + key_constraint_count > 8:
                raise UnsupportedFeatureError(
                    self.name,
                    "memory-optimized TYPE table index count",
                    "SQL Server 2014 and 2016 allow at most 8 indexes; use SQL Server 2017+.",
                )
        if expr.memory_optimized:
            has_key_constraint = any(
                type(constraint.branch)
                in {ColumnPrimaryKeyConstraint, ColumnUniqueConstraint}
                for column in expr.columns
                for constraint in column.constraints
            ) or any(
                type(constraint.branch)
                in {TablePrimaryKeyConstraint, TableUniqueConstraint}
                for constraint in constraint_definitions
            )
            if not has_key_constraint and not expr.indexes:
                raise ValueError(
                    "memory-optimized table TYPE requires at least one index "
                    "or PRIMARY KEY/UNIQUE constraint"
                )
        definition = f"AS TABLE ({', '.join(parts)})"
        if expr.memory_optimized:
            definition += " WITH (MEMORY_OPTIMIZED = ON)"
        return definition, tuple(params)

    def format_create_type_statement(
        self,
        expr: CreateTypeStatement,
    ) -> Tuple[str, tuple]:
        """Format CREATE TYPE for SQL Server.

        Raises:
            TypeError: ``expr`` is not a CreateTypeStatement.
            TypeError: ``expr.type`` is not a Type. A table handed here would
                render as a well-formed ``CREATE TYPE`` over that table's name.
            TypeError: ``expr.definition`` is not a TypeDefinition.
        """
        if not isinstance(expr, CreateTypeStatement):
            raise TypeError("expr must be a CreateTypeStatement")
        if expr.if_not_exists and expr.or_replace:
            raise ValueError("CREATE TYPE IF NOT EXISTS and OR REPLACE are mutually exclusive")
        if not self.supports_type_objects() or not self.supports_create_type():
            raise UnsupportedFeatureError(self.name, "CREATE TYPE")
        if expr.if_not_exists and not self.supports_create_type_if_not_exists():
            raise UnsupportedFeatureError(self.name, "CREATE TYPE IF NOT EXISTS")
        if expr.or_replace and not self.supports_create_type_or_replace():
            raise UnsupportedFeatureError(self.name, "CREATE OR REPLACE TYPE")
        if not isinstance(expr.type, Type):
            raise TypeError(
                f"CreateTypeStatement.type must be a Type, "
                f"got {type(expr.type).__name__}"
            )
        if not isinstance(expr.definition, TypeDefinition):
            raise TypeError("definition must be a TypeDefinition instance")
        if not issubclass(type(expr.definition), self.supported_type_definitions()):
            raise UnsupportedFeatureError(
                self.name,
                f"TYPE definition {expr.definition.definition_kind}",
            )
        definition_sql, definition_params = expr.definition.to_sql()
        if definition_params:
            raise ValueError("CREATE TYPE must render without bind parameters")
        return f"CREATE TYPE {expr.type.to_sql()[0]} {definition_sql}", ()

    def format_alter_type_statement(
        self,
        expr: AlterTypeStatement,
    ) -> Tuple[str, tuple]:
        """Report that SQL Server has no ALTER TYPE.

        SQL Server has no ALTER TYPE statement: a TYPE's definition is fixed at
        creation, so the only route is to drop and recreate it. The kind check
        runs first because the refusal is about the statement, and a statement of
        the wrong kind should not be reported as a missing feature.

        Raises:
            TypeError: ``expr`` is not an AlterTypeStatement.
            UnsupportedFeatureError: Always, once *expr* is the right kind.
        """
        if not isinstance(expr, AlterTypeStatement):
            raise TypeError("expr must be an AlterTypeStatement")
        raise UnsupportedFeatureError(
            self.name,
            "ALTER TYPE",
            "SQL Server has no ALTER TYPE; drop and recreate the TYPE instead.",
        )

    def format_drop_type_statement(
        self,
        expr: Union[DropTypeStatement, SQLServerDropTypeExpression],
    ) -> Tuple[str, tuple]:
        """Format DROP TYPE for SQL Server.

        Raises:
            TypeError: ``expr`` is not a DropTypeStatement.
            TypeError: ``expr.type`` is not a Type. A table handed here would
                render as a well-formed ``DROP TYPE`` over that table's name.
        """
        if not isinstance(expr, DropTypeStatement):
            raise TypeError("expr must be a DropTypeStatement")
        if not isinstance(expr.type, Type):
            raise TypeError(
                f"DropTypeStatement.type must be a Type, "
                f"got {type(expr.type).__name__}"
            )
        if not self.supports_type_objects() or not self.supports_drop_type():
            raise UnsupportedFeatureError(self.name, "DROP TYPE")
        if expr.if_exists and not self.supports_drop_type_if_exists():
            raise UnsupportedFeatureError(
                self.name,
                "DROP TYPE IF EXISTS",
                "requires SQL Server 2016+.",
            )
        # CASCADE / RESTRICT are declared by the SQL Server DROP TYPE node;
        # the generic statement carries neither, so the dispatch is on the
        # declared class and the generic node never reaches the refusals.
        cascade = False
        restrict = False
        if isinstance(expr, SQLServerDropTypeExpression):
            cascade = expr.cascade
            restrict = expr.restrict
        if cascade and restrict:
            raise ValueError("CASCADE and RESTRICT are mutually exclusive")
        if cascade:
            raise UnsupportedFeatureError(self.name, "DROP TYPE CASCADE")
        if restrict:
            raise UnsupportedFeatureError(self.name, "DROP TYPE RESTRICT")
        parts = ["DROP TYPE"]
        if expr.if_exists:
            parts.append("IF EXISTS")
        parts.append(expr.type.to_sql()[0])
        return " ".join(parts), ()

    def format_type_definition(
        self,
        expr: TypeDefinition,
    ) -> Tuple[str, tuple]:
        """Render the body of a CREATE TYPE, whatever kind of definition it is.

        Raises:
            TypeError: ``expr`` is not a TypeDefinition. CREATE TYPE holds the
                definition in its own slot rather than naming one, so a wrong kind
                here would render as a well-formed type body.
        """
        if not isinstance(expr, TypeDefinition):
            raise TypeError("expr must be a TypeDefinition instance")
        if not issubclass(type(expr), self.supported_type_definitions()):
            raise UnsupportedFeatureError(
                self.name,
                f"TYPE definition {expr.definition_kind}",
            )
        if isinstance(expr, SQLServerAliasTypeDefinition):
            base_sql, base_params = expr.base_type.to_sql()
            if base_params:
                raise ValueError("TYPE base types must render without bind parameters")
            parts = [f"FROM {base_sql}"]
            if expr.nullability is True:
                parts.append("NOT NULL")
            elif expr.nullability is False:
                parts.append("NULL")
            return " ".join(parts), ()
        if isinstance(expr, SQLServerClrTypeDefinition):
            assembly_sql = self.format_identifier(expr.assembly_name)
            if expr.class_name is None:
                return f"EXTERNAL NAME {assembly_sql}", ()
            class_sql = self.format_identifier(expr.class_name)
            return f"EXTERNAL NAME {assembly_sql}.{class_sql}", ()
        if isinstance(expr, SQLServerTableTypeDefinition):
            return self._format_table_type_definition(expr)
        raise UnsupportedFeatureError(
            self.name,
            f"TYPE definition {expr.definition_kind}",
        )

    def format_type_alter_action(
        self,
        expr: TypeAlterAction,
    ) -> Tuple[str, tuple]:
        """Report that SQL Server has no ALTER TYPE, for an action asked directly.

        Raises:
            TypeError: ``expr`` is not a TypeAlterAction.
            UnsupportedFeatureError: Always, once *expr* is the right kind.
        """
        if not isinstance(expr, TypeAlterAction):
            raise TypeError("expr must be a TypeAlterAction instance")
        raise UnsupportedFeatureError(
            self.name,
            f"ALTER TYPE action {expr.action_kind}",
        )

    def format_rename_type_statement(
        self,
        expr: SQLServerRenameTypeStatement,
    ) -> Tuple[str, tuple]:
        """Format a TYPE rename as ``sp_rename``.

        ``expr.type_name`` and ``expr.schema_name`` are *not* stale attributes.
        They were listed as such because a reader compared this formatter with
        the ``Type`` object ``CREATE TYPE`` takes, and found no field of that
        name. Both belong to :class:`SQLServerRenameTypeStatement`: ``sp_rename``
        names its target as a string literal, so this statement never took the
        object. The name is turned into a :class:`Type` and rendered through the
        shared entry point by :meth:`_type_object_name` precisely so that the
        literal is spelled the way every other name is.

        Raises:
            TypeError: ``expr`` is not a SQLServerRenameTypeStatement.
        """
        if not isinstance(expr, SQLServerRenameTypeStatement):
            raise TypeError("expr must be a SQLServerRenameTypeStatement")
        if not self.supports_rename_type():
            raise UnsupportedFeatureError(
                self.name,
                "RENAME TYPE",
                "requires SQL Server 2005+.",
            )
        old_name = self._type_object_name(expr.type_name, expr.schema_name)
        return (
            f"EXECUTE sp_rename {self._format_nstring(old_name)}, "
            f"{self._format_nstring(expr.new_name)}, N'USERDATATYPE'",
            (),
        )


__all__ = ["SQLServerTypeDDLMixin"]
