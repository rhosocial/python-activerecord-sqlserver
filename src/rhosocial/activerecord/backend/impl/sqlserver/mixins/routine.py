# src/rhosocial/activerecord/backend/impl/sqlserver/mixins/routine.py
"""SQL Server stored procedure / function DDL mixin.

T-SQL ``CREATE PROCEDURE`` and ``CREATE FUNCTION`` use a distinctive syntax
(parameters with leading ``@``, ``RETURNS``, ``AS BEGIN ... END`` bodies)
that differs from the SQL/PSM form used by other backends. This mixin
provides the support switches and the formatters used by the
``SQLServerCreateProcedureStatement`` / ``SQLServerCreateFunctionStatement``
/ ``SQLServerDropRoutineStatement`` expressions.
"""

from typing import Any, List, Optional, Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.expression.objects import Function, Procedure

if TYPE_CHECKING:
    from ..expression.statements.ddl.routine import (
        SQLServerCreateFunctionStatement,
        SQLServerCreateProcedureStatement,
        SQLServerDropRoutineStatement,
    )


_SQL_SERVER_ROUTINE_VERSION = (9, 0, 0)

_SQL_SERVER_DROP_IF_EXISTS_VERSION = (13, 0, 0)

_ROUTINE_KINDS = ("PROCEDURE", "FUNCTION")


class SQLServerRoutineMixin:
    """SQL Server stored procedure / function capability and formatting."""

    #: This module aggregates statement kinds; it answers no single question.
    __capability_kind__ = "container"

    def supports_procedure_introspection(self) -> bool:
        """SQL Server answers for its procedures from ``sys.procedures``.

        The capability for the ``introspect procedures`` family, with bodies
        from ``OBJECT_DEFINITION``. Declared beside the routine DDL switches
        because both answer the same question about the same catalogue:
        whether this engine has procedures at all.
        """
        return True

    def supports_function_introspection(self) -> bool:
        """SQL Server answers for its functions from ``sys.objects``.

        The capability for the ``introspect functions`` family. The same
        catalogue row answers for procedures, so the two switches live
        together -- but they name different questions, and a caller asking
        about functions should not have to ask about procedures to find out.
        """
        return True

    def supports_create_procedure(self) -> bool:
        """CREATE PROCEDURE is supported since SQL Server 2005."""
        return self.version_at_least(_SQL_SERVER_ROUTINE_VERSION)  # type: ignore[attr-defined]

    def supports_create_function(self) -> bool:
        """CREATE FUNCTION is supported since SQL Server 2005."""
        return self.version_at_least(_SQL_SERVER_ROUTINE_VERSION)  # type: ignore[attr-defined]

    def supports_drop_procedure(self) -> bool:
        """DROP PROCEDURE is supported since SQL Server 2005."""
        return self.version_at_least(_SQL_SERVER_ROUTINE_VERSION)  # type: ignore[attr-defined]

    def supports_drop_function(self) -> bool:
        """DROP FUNCTION is supported since SQL Server 2005."""
        return self.version_at_least(_SQL_SERVER_ROUTINE_VERSION)  # type: ignore[attr-defined]

    def _routine_object_name(
        self,
        kind: str,
        name: str,
        schema: Optional[str] = None,
    ) -> str:
        """The qualified SQL name of a routine.

        T-SQL spells a routine ``[schema.]name`` -- and ``schema.name`` with the
        dot left in is accepted too, which is why the name may arrive either as
        one dotted string or as a name plus a separate schema. Both are read
        into the same :class:`Procedure` / :class:`Function` object and
        formatted through the shared qualified-name entry point; a name that
        supplies both ways at once is rejected there rather than resolved one
        way or the other.
        """
        routine_class = Function if kind.upper() == "FUNCTION" else Procedure
        return self.qualified_object_name_from_dotted(
            routine_class, name, schema_name=schema
        )

    @staticmethod
    def _format_params(parameters: List[Any]) -> str:
        """Normalize procedure/function parameters into a SQL fragment.

        Accepts either raw parameter strings (``"@x INT"``) or dictionaries
        with ``name`` / ``type`` keys (matching the core
        ``CreateFunctionStatement`` convention).

        Raises:
            TypeError: A parameter is neither a string nor a dict. A parameter is
                part of the statement's signature rather than a bind value, so a
                wrong kind cannot format.
        """
        parts = []
        for param in parameters:
            if isinstance(param, str):
                parts.append(param)
            elif isinstance(param, dict):
                name = param.get("name", "")
                param_type = param.get("type", "")
                if name and param_type:
                    parts.append(f"{name} {param_type}")
                elif param_type:
                    parts.append(param_type)
                else:
                    raise ValueError(f"parameter dict requires name/type, got {param!r}")
            else:
                raise TypeError(
                    f"parameters must be str or dict, got {type(param).__name__}"
                )
        return ", ".join(parts)

    def _get_routine_name(self, expr: Any) -> str:
        # Every routine expression names itself through its declared ``name``
        # field; the shadowed core function statement has no such field and
        # fails here explicitly rather than reading as an empty name.
        return expr.name

    def format_create_procedure_statement(
        self, expr: "SQLServerCreateProcedureStatement"
    ) -> Tuple[str, tuple]:
        """Format CREATE PROCEDURE for SQL Server (2005+).

        SQL Syntax:
            CREATE [OR ALTER] PROCEDURE [schema.]name @x INT, ...
            AS BEGIN <body> END;

        Args:
            expr: The procedure expression. ``parameters`` may be raw
                ``"@x INT"`` strings or ``{"name": ..., "type": ...}`` dicts;
                ``body`` is passed through verbatim.
        """
        self.check_feature_support(  # type: ignore[attr-defined]
            "supports_create_procedure",
            "CREATE PROCEDURE",
            "requires SQL Server 2005+.",
        )
        name = self._get_routine_name(expr)
        if not name:
            raise ValueError("procedure name is required")

        parts = ["CREATE"]
        if expr.or_alter:
            parts.append("OR ALTER")
        parts.append("PROCEDURE")
        parts.append(self._routine_object_name("PROCEDURE", name, expr.schema))

        parameters = expr.parameters or []
        if parameters:
            parts.append(self._format_params(list(parameters)))

        if not expr.body:
            raise ValueError("routine body is required")
        parts.append(f"AS BEGIN {expr.body} END;")
        return " ".join(parts), ()

    def format_create_function_statement(
        self, expr: "SQLServerCreateFunctionStatement"
    ) -> Tuple[str, tuple]:
        """Format CREATE FUNCTION for SQL Server (2005+).

        SQL Syntax:
            CREATE [OR ALTER] FUNCTION [schema.]name (@x INT, ...)
            RETURNS data_type AS BEGIN <body> END;

        Args:
            expr: The function expression. ``returns`` holds the scalar
                return type; ``body`` is passed through verbatim.
        """
        self.check_feature_support(  # type: ignore[attr-defined]
            "supports_create_function",
            "CREATE FUNCTION",
            "requires SQL Server 2005+.",
        )
        name = self._get_routine_name(expr)
        if not name:
            raise ValueError("function name is required")
        if not expr.returns:
            raise ValueError("RETURNS type is required for a scalar function")

        parts = ["CREATE"]
        if expr.or_alter:
            parts.append("OR ALTER")
        parts.append("FUNCTION")
        parts.append(self._routine_object_name("FUNCTION", name, expr.schema))

        parameters = expr.parameters or []
        parts.append(f"({self._format_params(list(parameters))})")
        parts.append(f"RETURNS {expr.returns}")
        if not expr.body:
            raise ValueError("function body is required")
        parts.append(f"AS BEGIN {expr.body} END;")
        return " ".join(parts), ()

    def format_drop_routine_statement(
        self, expr: "SQLServerDropRoutineStatement"
    ) -> Tuple[str, tuple]:
        """Format DROP PROCEDURE / DROP FUNCTION for SQL Server (2005+).

        SQL Syntax:
            DROP PROCEDURE [IF EXISTS] [schema.]name;
            DROP FUNCTION  [IF EXISTS] [schema.]name;

        ``IF EXISTS`` is formatted only on SQL Server 2016+.
        """
        kind = expr.kind.upper()
        if kind not in _ROUTINE_KINDS:
            raise ValueError(f"kind must be one of {_ROUTINE_KINDS}, got {kind!r}")

        support_method = f"supports_drop_{kind.lower()}"
        self.check_feature_support(  # type: ignore[attr-defined]
            support_method,
            f"DROP {kind}",
            "requires SQL Server 2005+.",
        )

        name = self._get_routine_name(expr)
        if not name:
            raise ValueError("routine name is required")

        parts = ["DROP", kind]
        if expr.if_exists and self.version >= _SQL_SERVER_DROP_IF_EXISTS_VERSION:  # type: ignore[attr-defined]
            parts.append("IF EXISTS")
        parts.append(self._routine_object_name(kind, name, expr.schema))
        return " ".join(parts), ()
