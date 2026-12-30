# src/rhosocial/activerecord/backend/impl/sqlserver/functions/string.py
"""
SQL Server string function factories.

Functions: string_agg, concat_ws, trim, format
"""

from typing import Union, Any, TYPE_CHECKING, List, Optional

from rhosocial.activerecord.backend.expression import TrimExpression, bases
from rhosocial.activerecord.backend.expression.column_types import Column
from rhosocial.activerecord.backend.expression.functions import FunctionCall
from rhosocial.activerecord.backend.expression.query_parts import OrderByClause
from rhosocial.activerecord.backend.expression.value_types import Parameter

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.dialect import SQLDialectBase
    from ..dialect import SQLServerDialect


def _convert_to_expression(
    dialect: "SQLDialectBase",
    expr: Union[str, "bases.BaseExpression"],
    handle_numeric_literals: bool = True,
) -> "bases.BaseExpression":
    """Convert an input value to a BaseExpression."""
    if isinstance(expr, bases.BaseExpression):
        return expr
    elif handle_numeric_literals and isinstance(expr, (int, float)):
        return Parameter(dialect, expr)
    else:
        return Column(dialect, expr)


def string_agg(
    dialect: "SQLServerDialect",
    expression: Union[str, "bases.BaseExpression"],
    separator: str,
    order_by: Optional[List[Union[str, "bases.BaseExpression"]]] = None,
    within_group: bool = False,
) -> "FunctionCall":
    """Creates a STRING_AGG function call (SQL Server 2017+)."""
    expr = _convert_to_expression(dialect, expression)
    sep = Parameter(dialect, separator)
    
    args = [expr, sep]
    
    if order_by:
        order_args = [_convert_to_expression(dialect, o) for o in order_by]
        order_clause = OrderByClause(dialect, order_args)
        return FunctionCall(dialect, "STRING_AGG", args, order=order_clause)
    
    return FunctionCall(dialect, "STRING_AGG", args)


def concat_ws(
    dialect: "SQLServerDialect",
    separator: str,
    *expressions: Any,
) -> "FunctionCall":
    """Creates a CONCAT_WS function call (SQL Server 2017+)."""
    sep = Parameter(dialect, separator)
    args = [sep]
    args.extend(_convert_to_expression(dialect, e) for e in expressions)
    return FunctionCall(dialect, "CONCAT_WS", args)


def trim(
    dialect: "SQLServerDialect",
    expression: Union[str, "bases.BaseExpression"],
    characters: Optional[str] = None,
) -> "TrimExpression":
    """Creates a TRIM node (SQL Server 2017+ for the characters form).

    Created through the core ``TRIM`` node rather than a generic call, so the
    dialect's ``format_trim_expression`` owns the T-SQL spelling -- which
    puts the character set *before* the operand (``TRIM(chars FROM x)``):
    the two-argument call shape this factory used to emit is not T-SQL at
    all. BOTH is the direction SQL Server's TRIM has always trimmed.
    """
    expr = _convert_to_expression(dialect, expression)

    if characters:
        char_literal = Parameter(dialect, characters)
        return TrimExpression(dialect, expr, char_literal)

    return TrimExpression(dialect, expr)


def format(
    dialect: "SQLServerDialect",
    value: Union[str, "bases.BaseExpression"],
    format: str,
    culture: Optional[str] = None,
) -> "FunctionCall":
    """Creates a FORMAT function call."""
    val_expr = _convert_to_expression(dialect, value)
    fmt = Parameter(dialect, format)
    args = [val_expr, fmt]
    
    if culture:
        culture_expr = Parameter(dialect, culture)
        args.append(culture_expr)
    
    return FunctionCall(dialect, "FORMAT", args)


def string_split(
    dialect: "SQLServerDialect",
    string: Union[str, "bases.BaseExpression"],
    separator: str,
    enable_ordinal: bool = False,
) -> "FunctionCall":
    """Creates a STRING_SPLIT function call (SQL Server 2016+)."""
    str_expr = _convert_to_expression(dialect, string)
    sep = Parameter(dialect, separator)
    args = [str_expr, sep]
    
    if enable_ordinal and dialect.version >= (14, 0, 1):
        ordinal = Parameter(dialect, True)
        args.append(ordinal)
    
    return FunctionCall(dialect, "STRING_SPLIT", args)


def find_in_set(
    dialect: "SQLServerDialect",
    value: Union[str, "bases.BaseExpression"],
    set_column: Union[str, "bases.BaseExpression"],
) -> "FunctionCall":
    """Creates a FIND_IN_SET function call (approximation).

    SQL Server has no FIND_IN_SET; membership in a comma-separated value
    is checked with a LIKE predicate.
    """
    return FunctionCall(
        dialect,
        "FIND_IN_SET",
        [_convert_to_expression(dialect, value), _convert_to_expression(dialect, set_column)],
    )


def elt(
    dialect: "SQLServerDialect",
    index: Union[int, str, "bases.BaseExpression"],
    *values: Any,
) -> "FunctionCall":
    """Creates an ELT function call (approximation; SQL Server uses CHOOSE)."""
    args = [_convert_to_expression(dialect, index)]
    args.extend(_convert_to_expression(dialect, v) for v in values)
    return FunctionCall(dialect, "ELT", args)


def field(
    dialect: "SQLServerDialect",
    value: Union[str, "bases.BaseExpression"],
    *values: Any,
) -> "FunctionCall":
    """Creates a FIELD function call (approximation; SQL Server lacks one)."""
    args = [_convert_to_expression(dialect, value)]
    args.extend(_convert_to_expression(dialect, v) for v in values)
    return FunctionCall(dialect, "FIELD", args)


def match_against(
    dialect: "SQLServerDialect",
    column: Union[str, "bases.BaseExpression"],
    search_string: str,
) -> "FunctionCall":
    """Creates a CONTAINS function call (SQL Server equivalent of MATCH_AGAINST).

    CONTAINS performs SQL Server full-text search (2005+).
    """
    return FunctionCall(
        dialect,
        "CONTAINS",
        [_convert_to_expression(dialect, column), Parameter(dialect, search_string)],
    )