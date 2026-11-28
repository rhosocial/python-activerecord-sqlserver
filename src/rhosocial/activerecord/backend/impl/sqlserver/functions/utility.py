# src/rhosocial/activerecord/backend/impl/sqlserver/functions/utility.py
"""
SQL Server utility function factories.

Functions: iif, choose, try_cast, try_convert, try_parse, choose
"""

from typing import Union, Any, Optional, TYPE_CHECKING

from rhosocial.activerecord.backend.expression import bases
from rhosocial.activerecord.backend.expression.column_types import Column
from rhosocial.activerecord.backend.expression.functions import FunctionCall
from rhosocial.activerecord.backend.expression.functions import CoalesceFunction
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


def iif(
    dialect: "SQLServerDialect",
    condition: Union[str, "bases.BaseExpression"],
    true_value: Any,
    false_value: Any,
) -> "FunctionCall":
    """Creates an IIF function call (SQL Server 2012+)."""
    cond_expr = _convert_to_expression(dialect, condition)
    true_expr = _convert_to_expression(dialect, true_value)
    false_expr = _convert_to_expression(dialect, false_value)
    
    return FunctionCall(dialect, "IIF", [cond_expr, true_expr, false_expr])


def choose(
    dialect: "SQLServerDialect",
    index: Union[int, "bases.BaseExpression"],
    *choices: Any,
) -> "FunctionCall":
    """Creates a CHOOSE function call (SQL Server 2012+)."""
    idx_expr = _convert_to_expression(dialect, index)
    choice_exprs = [_convert_to_expression(dialect, c) for c in choices]
    
    return FunctionCall(dialect, "CHOOSE", [idx_expr, *choice_exprs])


def try_cast(
    dialect: "SQLServerDialect",
    expression: Any,
    data_type: str,
) -> "FunctionCall":
    """Creates a TRY_CAST function call (SQL Server 2012+)."""
    expr = _convert_to_expression(dialect, expression)
    type_expr = Parameter(dialect, data_type)
    
    return FunctionCall(dialect, "TRY_CAST", [expr, type_expr])


def try_convert(
    dialect: "SQLServerDialect",
    data_type: str,
    expression: Any,
    style: Optional[int] = None,
) -> "FunctionCall":
    """Creates a TRY_CONVERT function call (SQL Server 2012+)."""
    type_expr = Parameter(dialect, data_type)
    expr = _convert_to_expression(dialect, expression)
    args = [type_expr, expr]
    
    if style is not None:
        args.append(Parameter(dialect, style))
    
    return FunctionCall(dialect, "TRY_CONVERT", args)


def try_parse(
    dialect: "SQLServerDialect",
    expression: Any,
    data_type: str,
    culture: Optional[str] = None,
) -> "FunctionCall":
    """Creates a TRY_PARSE function call (SQL Server 2012+)."""
    expr = _convert_to_expression(dialect, expression)
    type_expr = Parameter(dialect, data_type)
    args = [expr, type_expr]
    
    if culture:
        culture_expr = Parameter(dialect, culture)
        args.append(culture_expr)
    
    return FunctionCall(dialect, "TRY_PARSE", args)


def coalesce(
    dialect: "SQLServerDialect",
    *expressions: Any,
) -> "CoalesceFunction":
    """Creates a COALESCE node through its class.

    The classed node owns the kind and dispatches to its own formatter
    (core 9b559030). The argument conversion this factory has always
    applied -- a bare string names a column, a number becomes a literal --
    is unchanged; only the node the operands ride on changed.
    """
    exprs = [_convert_to_expression(dialect, e) for e in expressions]
    return CoalesceFunction(dialect, *exprs)


def nullif(
    dialect: "SQLServerDialect",
    expression: Any,
    compare_value: Any,
) -> "FunctionCall":
    """Creates a NULLIF function call."""
    expr = _convert_to_expression(dialect, expression)
    compare_expr = _convert_to_expression(dialect, compare_value)
    return FunctionCall(dialect, "NULLIF", [expr, compare_expr])