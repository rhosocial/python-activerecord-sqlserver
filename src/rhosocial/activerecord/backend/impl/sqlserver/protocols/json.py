# src/rhosocial/activerecord/backend/impl/sqlserver/protocols/json.py
from typing import TYPE_CHECKING, Protocol, Tuple, runtime_checkable

if TYPE_CHECKING:  # pragma: no cover
    from ..expression.functions.json import (
        SQLServerJSONArrayExpression,
        SQLServerJSONContainsExpression,
        SQLServerJSONExtractExpression,
        SQLServerJSONObjectExpression,
        SQLServerJSONRemoveExpression,
        SQLServerJSONSetExpression,
        SQLServerJSONTypeExpression,
        SQLServerJSONUnquoteExpression,
        SQLServerJSONValidExpression,
    )

from rhosocial.activerecord.backend.dialect.protocols import JSONSupport


@runtime_checkable
class SQLServerJSONSupport(JSONSupport, Protocol):
    def is_json_function_available(self, function_name: str) -> bool:
        """Whether the named JSON function exists on this server version.

        A name lookup, not a capability switch: availability depends on which
        function is asked about.
        """
        ...

    def format_json_extract_expression(self, expr: "SQLServerJSONExtractExpression") -> Tuple[str, tuple]: ...

    def format_json_unquote_expression(self, expr: "SQLServerJSONUnquoteExpression") -> Tuple[str, tuple]: ...

    def format_json_object_expression(self, expr: "SQLServerJSONObjectExpression") -> Tuple[str, tuple]: ...

    def format_json_array_expression(self, expr: "SQLServerJSONArrayExpression") -> Tuple[str, tuple]: ...

    def format_json_contains_expression(self, expr: "SQLServerJSONContainsExpression") -> Tuple[str, tuple]: ...

    def format_json_set_expression(self, expr: "SQLServerJSONSetExpression") -> Tuple[str, tuple]: ...

    def format_json_remove_expression(self, expr: "SQLServerJSONRemoveExpression") -> Tuple[str, tuple]: ...

    def format_json_type_expression(self, expr: "SQLServerJSONTypeExpression") -> Tuple[str, tuple]: ...

    def format_json_valid_expression(self, expr: "SQLServerJSONValidExpression") -> Tuple[str, tuple]: ...
