# src/rhosocial/activerecord/backend/impl/sqlserver/mixins/protocol_support.py
"""SQL Server protocol support mixin.

Implements the SQL Server-specific protocol contracts declared in
``protocols/``. Two kinds of member live here, and they are the two halves of
one renderer:

* the ``format_*`` methods that render the nodes whose only dialect home is
  this backend -- the full-text statements and predicates, the TRY_CAST /
  TRY_CONVERT nodes and the table-hint clause. Each node names one of these
  through ``format_method``, and nothing else renders it;
* the ``render_*`` convenience methods, which take a name and its arguments,
  build the node and call the same formatter. A node handed here directly and
  a node built from its parts therefore render through exactly one method.

Still-missing capabilities (temporal DDL, indexed views) raise
``UnsupportedFeatureError`` with a clear message instead of silently returning
a stub.
"""

from typing import TYPE_CHECKING, Any, List, Optional, Tuple

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression.objects import Index, Table, View
from rhosocial.activerecord.backend.expression.sources.query_sources import (
    SetOperation,
    ValuesExpression,
)

from ..suggestion.string_concatenation_suggestion import (
    SQLServerStringConcatenationSuggestionMixin,
)

if TYPE_CHECKING:
    from ..expression.operators.dml import SQLServerSelectIntoExpression
    from ..expression.statements.fulltext import (
        SQLServerCreateFullTextCatalogStatement,
        SQLServerCreateFullTextIndexStatement,
        SQLServerDropFullTextCatalogStatement,
        SQLServerDropFullTextIndexStatement,
    )
    from ..expression.functions.functions import (
        SQLServerContainsPredicate,
        SQLServerFreetextPredicate,
        SQLServerTryCastExpression,
        SQLServerTryConvertExpression,
    )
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
    from ..expression.value_types.set_type import (
        SQLServerFindInSetExpression,
        SQLServerSetContainsExpression,
        SQLServerSetLiteralExpression,
    )
    from ..expression.functions.spatial import (
        SQLServerCreateSpatialIndexStatement,
        SQLServerSpatialLiteralExpression,
        SQLServerSTAsGeoJSONExpression,
        SQLServerSTAsTextExpression,
        SQLServerSTContainsExpression,
        SQLServerSTDistanceExpression,
        SQLServerSTDistanceSphereExpression,
        SQLServerSTGeomFromTextExpression,
        SQLServerSTIntersectsExpression,
        SQLServerSTWithinExpression,
    )


class SQLServerProtocolSupportMixin(SQLServerStringConcatenationSuggestionMixin):
    """SQL Server protocol contracts: one formatter per node, plus part-built entry points."""

    #: This module aggregates protocol formatters; it answers no single question.
    __capability_kind__ = "container"

    #: SQL Server reads ``||`` as logical OR, so ``CONCAT`` is the only
    #: unambiguous spelling.
    STRING_CONCATENATION = "CONCAT"

    def supports_output_clause(self) -> bool:
        """SQL Server supports the OUTPUT clause."""
        return True

    def render_output_clause(
        self, columns: List[str], clause_type: str = "inserted"
    ) -> Tuple[str, tuple]:
        """Format an OUTPUT clause delegating to format_returning_clause.

        Args:
            columns: Output column names.
            clause_type: Virtual table prefix, either ``inserted`` or ``deleted``.

        Returns:
            Tuple of (SQL string, params tuple), e.g. ``OUTPUT INSERTED.[id]``.
        """
        from rhosocial.activerecord.backend.expression.column_types import Column
        from rhosocial.activerecord.backend.expression.statements import ReturningClause

        default_table = clause_type.upper()
        expressions = [Column(self, col) for col in columns]
        clause = ReturningClause(self, expressions)
        return self.render_returning_clause(clause, default_table)

    def supports_offset_fetch(self) -> bool:
        """OFFSET FETCH pagination requires SQL Server 2012+."""
        return self.version_at_least((11, 0, 0))

    def supports_order_by_in_subquery(self) -> bool:
        """ORDER BY in subqueries is allowed with TOP/OFFSET FETCH (2012+)."""
        return self.version_at_least((11, 0, 0))

    def supports_fulltext_catalog(self) -> bool:
        """FULLTEXT catalogs require SQL Server 2005+."""
        return self.version_at_least((9, 0, 0))

    def format_create_full_text_catalog_statement(
        self, expr: "SQLServerCreateFullTextCatalogStatement"
    ) -> Tuple[str, tuple]:
        """Format CREATE FULLTEXT CATALOG statement (2005+).

        SQL Syntax:
            CREATE FULLTEXT CATALOG catalog_name [AS DEFAULT]

        Args:
            expr: The statement node; ``catalog_name`` names the catalog and
                ``is_default`` appends ``AS DEFAULT`` to make it the database
                default.

        Returns:
            Tuple of (SQL string, params tuple).
        """
        self.check_feature_support(
            "supports_fulltext_catalog",
            "FULLTEXT catalogs",
            "requires SQL Server 2005+.",
        )
        sql = f"CREATE FULLTEXT CATALOG {self.format_identifier(expr.catalog_name)}"
        if expr.is_default:
            sql += " AS DEFAULT"
        return sql, ()

    def render_create_full_text_catalog_statement(
        self, catalog_name: str, as_default: bool = False
    ) -> Tuple[str, tuple]:
        """Format CREATE FULLTEXT CATALOG statement from its parts."""
        from ..expression.statements.fulltext import SQLServerCreateFullTextCatalogStatement

        return self.format_create_full_text_catalog_statement(
            SQLServerCreateFullTextCatalogStatement(self, catalog_name, as_default)
        )

    def format_drop_full_text_catalog_statement(
        self, expr: "SQLServerDropFullTextCatalogStatement"
    ) -> Tuple[str, tuple]:
        """Format DROP FULLTEXT CATALOG statement (2005+).

        SQL Syntax:
            DROP FULLTEXT CATALOG catalog_name
        """
        self.check_feature_support(
            "supports_fulltext_catalog",
            "FULLTEXT catalogs",
            "requires SQL Server 2005+.",
        )
        return f"DROP FULLTEXT CATALOG {self.format_identifier(expr.catalog_name)}", ()

    def format_create_full_text_index_statement(
        self, expr: "SQLServerCreateFullTextIndexStatement"
    ) -> Tuple[str, tuple]:
        """Format CREATE FULLTEXT INDEX statement (2005+).

        SQL Syntax:
            CREATE FULLTEXT INDEX ON table (column, ...)
            KEY INDEX unique_index ON catalog_name

        The table and the key index are schema-scoped objects and go through the
        shared qualified-name entry point. The full-text catalog is **not** a
        schema object: SQL Server scopes it to the database, not to a schema,
        so it stays a plain identifier.
        """
        self.check_feature_support(
            "supports_fulltext_catalog",
            "FULLTEXT indexes",
            "requires SQL Server 2005+.",
        )
        columns_str = ", ".join(self.format_identifier(col) for col in expr.columns)
        sql = (
            f"CREATE FULLTEXT INDEX ON "
            f"{self.qualified_object_name(Table, expr.table)} "
            f"({columns_str}) KEY INDEX "
            f"{self.qualified_object_name(Index, expr.key_index)} "
            f"ON {self.format_identifier(expr.catalog_name)}"
        )
        return sql, ()

    def render_create_full_text_index_statement(
        self,
        table: str,
        columns: List[str],
        key_index: str,
        catalog_name: str,
    ) -> Tuple[str, tuple]:
        """Format CREATE FULLTEXT INDEX statement from its parts."""
        from ..expression.statements.fulltext import SQLServerCreateFullTextIndexStatement

        return self.format_create_full_text_index_statement(
            SQLServerCreateFullTextIndexStatement(
                self, table, columns, key_index, catalog_name
            )
        )

    def format_drop_full_text_index_statement(
        self, expr: "SQLServerDropFullTextIndexStatement"
    ) -> Tuple[str, tuple]:
        """Format DROP FULLTEXT INDEX statement (2005+).

        SQL Syntax:
            DROP FULLTEXT INDEX ON table
        """
        self.check_feature_support(
            "supports_fulltext_catalog",
            "FULLTEXT indexes",
            "requires SQL Server 2005+.",
        )
        return (
            f"DROP FULLTEXT INDEX ON {self.qualified_object_name(Table, expr.table)}",
            (),
        )

    def format_sqlserver_contains_predicate(
        self, expr: "SQLServerContainsPredicate"
    ) -> Tuple[str, tuple]:
        """Format a CONTAINS full-text search predicate."""
        col = self.format_identifier(expr.column)
        sql = f"CONTAINS({col}, '{expr.search_string.replace(chr(39), chr(39)+chr(39))}'"
        if expr.language:
            sql += f", LANGUAGE '{expr.language}'"
        sql += ")"
        return sql, ()

    def format_sqlserver_freetext_predicate(
        self, expr: "SQLServerFreetextPredicate"
    ) -> Tuple[str, tuple]:
        """Format a FREETEXT full-text search predicate."""
        col = self.format_identifier(expr.column)
        sql = f"FREETEXT({col}, '{expr.search_string.replace(chr(39), chr(39)+chr(39))}'"
        if expr.language:
            sql += f", LANGUAGE '{expr.language}'"
        sql += ")"
        return sql, ()

    def render_contains_predicate(self, column: str, search_string: str) -> Tuple[str, tuple]:
        """Format a CONTAINS predicate delegating to format_fulltext_match."""
        from rhosocial.activerecord.backend.expression.statements import FulltextMatch
        expr = FulltextMatch(self, [column], search_string)
        return self.format_fulltext_match(expr)

    def render_freetext_predicate(self, column: str, search_string: str) -> Tuple[str, tuple]:
        """Format a FREETEXT predicate."""
        from ..expression.functions.functions import SQLServerFreetextPredicate

        return self.format_sqlserver_freetext_predicate(
            SQLServerFreetextPredicate(self, column, search_string)
        )

    def render_containstable_function(
        self, table: str, column: str, search_string: str, top_n: Optional[int] = None
    ) -> Tuple[str, tuple]:
        """Format a CONTAINSTABLE full-text table function."""
        escaped = search_string.replace("'", "''")
        sql = (
            f"CONTAINSTABLE({self.qualified_object_name(Table, table)}, "
            f"{self.format_identifier(column)}, '{escaped}'"
        )
        if top_n is not None:
            sql += f", {top_n}"
        sql += ")"
        return sql, ()

    def supports_readpast(self) -> bool:
        """READPAST hint requires SQL Server 2019+."""
        return self.version_at_least((15, 0, 0))

    def render_table_hint_locking(self, expr: str) -> Tuple[str, tuple]:
        """Format a locking table hint delegating to SQLServerTableHintClause."""
        from ..expression.query_parts.locking import SQLServerTableHint, SQLServerTableHintClause

        hint_type = expr.upper()
        hints = [SQLServerTableHint("UPDLOCK"), SQLServerTableHint("ROWLOCK")]
        if "READPAST" in hint_type and self.supports_readpast():
            hints.append(SQLServerTableHint("READPAST"))
        clause = SQLServerTableHintClause(self, hints)
        return clause.to_sql()

    def supports_try_cast(self) -> bool:
        """TRY_CAST requires SQL Server 2012+."""
        return self.version_at_least((11, 0, 0))

    def supports_try_convert(self) -> bool:
        """TRY_CONVERT requires SQL Server 2012+."""
        return self.version_at_least((11, 0, 0))

    def format_sqlserver_try_cast_expression(
        self, expr: "SQLServerTryCastExpression"
    ) -> Tuple[str, tuple]:
        """Format TRY_CAST(expr AS type) (SQL Server 2012+).

        Args:
            expr: The node; ``expression`` is either a SQL node or a raw
                fragment, and ``target_type`` names the type to cast to.

        Returns:
            Tuple of (SQL string, params tuple), e.g. ``(TRY_CAST(a AS INT), ())``.
        """
        from rhosocial.activerecord.backend.expression.bases import BaseExpression
        from rhosocial.activerecord.backend.expression.types import DataType

        if isinstance(expr.expression, BaseExpression):
            expr_sql, expr_params = expr.expression.to_sql()
        else:
            expr_sql, expr_params = str(expr.expression), ()
        target_sql, _ = DataType.as_type(self, expr.target_type).to_sql()
        return f"TRY_CAST({expr_sql} AS {target_sql})", expr_params

    def render_try_cast_expression(self, expr_sql: str, target_type: str) -> Tuple[str, tuple]:
        """Format TRY_CAST(expr AS type)."""
        from ..expression.functions.functions import SQLServerTryCastExpression

        return self.format_sqlserver_try_cast_expression(
            SQLServerTryCastExpression(self, expr_sql, target_type)
        )

    def format_sqlserver_try_convert_expression(
        self, expr: "SQLServerTryConvertExpression"
    ) -> Tuple[str, tuple]:
        """Format TRY_CONVERT(type, expr[, style]) (SQL Server 2012+).

        Args:
            expr: The node; ``style`` is appended only when it is set, because
                T-SQL reads a missing style as the type's default.

        Returns:
            Tuple of (SQL string, params tuple).
        """
        from rhosocial.activerecord.backend.expression.bases import BaseExpression
        from rhosocial.activerecord.backend.expression.types import DataType

        if isinstance(expr.expression, BaseExpression):
            expr_sql, expr_params = expr.expression.to_sql()
        else:
            expr_sql, expr_params = str(expr.expression), ()
        target_sql, _ = DataType.as_type(self, expr.target_type).to_sql()
        sql = f"TRY_CONVERT({target_sql}, {expr_sql}"
        if expr.style is not None:
            sql += f", {expr.style}"
        sql += ")"
        return sql, expr_params

    def render_try_convert_expression(
        self, expr_sql: str, target_type: str, style: Optional[int] = None
    ) -> Tuple[str, tuple]:
        """Format TRY_CONVERT(type, expr[, style])."""
        from ..expression.functions.functions import SQLServerTryConvertExpression

        return self.format_sqlserver_try_convert_expression(
            SQLServerTryConvertExpression(self, target_type, expr_sql, style)
        )

    def supports_table_hints(self) -> bool:
        """SQL Server supports WITH (...) table hints."""
        return True

    def render_table_hint(self, expr: List[str]) -> Tuple[str, tuple]:
        """Format a WITH (hint1, hint2, ...) table hint clause."""
        from ..expression.query_parts.locking import SQLServerTableHint, SQLServerTableHintClause

        clause = SQLServerTableHintClause(
            self, [SQLServerTableHint(hint) for hint in expr]
        )
        return clause.to_sql()

    def supports_select_into(self) -> bool:
        """SQL Server supports SELECT INTO."""
        return True

    def supports_tablesample(self) -> bool:
        """SQL Server supports TABLESAMPLE since 2005."""
        return self.version_at_least((9, 0, 0))

    def render_tablesample_clause(
        self,
        sample: int,
        percentage: bool = False,
        repeatable: Optional[int] = None,
    ) -> Tuple[str, tuple]:
        """Format a TABLESAMPLE clause (SQL Server 2005+).

        SQL Syntax:
            TABLESAMPLE (n ROWS | n PERCENT) [REPEATABLE (seed)]

        Args:
            sample: Row count or percent value.
            percentage: If True, emit ``PERCENT`` instead of ``ROWS``.
            repeatable: Optional REPEATABLE seed for reproducible sampling.

        Returns:
            Tuple of (SQL string, params tuple), e.g.
            ``(TABLESAMPLE (10 ROWS) REPEATABLE (42), ())``.
        """
        unit = "PERCENT" if percentage else "ROWS"
        clause = f"TABLESAMPLE ({sample} {unit})"
        if repeatable is not None:
            clause += f" REPEATABLE ({repeatable})"
        return clause, ()

    def format_select_into_statement(
        self, expr: "SQLServerSelectIntoExpression"
    ) -> Tuple[str, tuple]:
        """Format a SELECT INTO statement (all SQL Server versions).

        SQL Syntax:
            SELECT ... INTO [new_table] FROM ... WHERE ...

        The target table is taken from ``expr.select_into_table``. T-SQL puts
        the INTO clause between the select list and the FROM clause, so the
        statement is composed from its own parts rather than patched after
        rendering: the projection is rendered with the INTO clause attached to
        it, then the clauses that follow the projection are rendered. The
        boundary between the two is what the node's clauses *are*, never a
        position searched for in the text.
        """
        if self.strict_validation:
            expr.validate(strict=True)
        if not expr.select_into_table:
            raise ValueError("select_into_table is required for SELECT INTO")

        head_sql, head_params = self.format_select_into_head(expr)
        tail_sql, tail_params = self.format_query_tail(expr)
        return f"{head_sql}{tail_sql}", tuple(head_params + tail_params)

    def format_select_into_head(self, expr: "SQLServerSelectIntoExpression") -> Tuple[str, tuple]:
        """Render the SELECT projection with the INTO clause after it.

        The projection is rendered item by item, so the INTO clause lands
        exactly where T-SQL wants it -- right after the last select item --
        without the rendered text being taken apart again.
        """
        select_parts: List[str] = []
        params: List[Any] = []
        for item in expr.select:
            item_sql, item_params = item.to_sql()
            select_parts.append(item_sql)
            params.extend(item_params)
        modifier = f" {expr.select_modifier.keyword}" if expr.select_modifier else ""
        target = self.qualified_object_name(Table, expr.select_into_table)
        return f"SELECT{modifier} {', '.join(select_parts)} INTO {target}", params

    def format_query_tail(self, expr: "SQLServerSelectIntoExpression") -> Tuple[str, tuple]:
        """Render the clauses a query carries after its projection.

        The generic query formatter writes projection and tail in one pass,
        which leaves no place for the INTO clause; this renders the tail
        alone so the two halves can be put together in T-SQL's order. Each
        clause object renders itself, so a clause the dialect spells its own
        way (OFFSET/FETCH here) keeps that spelling.

        Bind parameters follow the clauses' order in the statement, so the
        placeholders in the text and the values in the tuple line up.
        """
        tail_parts: List[str] = []
        params: List[Any] = []

        from_sql, from_params = self.format_from_clause_source(expr.from_)
        if from_sql:
            tail_parts.append(from_sql)
            params.extend(from_params)
        for clause in (
            expr.where,
            expr.group_by_having,
            expr.qualify,
            expr.order_by,
            expr.limit_offset,
            expr.for_update,
        ):
            if clause is None:
                continue
            clause_sql, clause_params = clause.to_sql()
            if clause_sql:
                tail_parts.append(f" {clause_sql}")
                params.extend(clause_params)
        return "".join(tail_parts), params

    def format_from_clause_source(self, source: Any) -> Tuple[str, tuple]:
        """Render the FROM clause from a query's source value.

        The source is a name, one source expression, or a list of them; a
        VALUES list and a set operation need parentheses to stand as a
        source. What arrives here decides which of those it is.
        """
        if not source:
            return "", []
        if isinstance(source, str):
            return f" FROM {self.format_identifier(source)}", []
        if isinstance(source, list):
            parts: List[str] = []
            params: List[Any] = []
            for item in source:
                item_sql, item_params = self.format_from_source(item)
                parts.append(item_sql)
                params.extend(item_params)
            return f" FROM {', '.join(parts)}", params
        source_sql, source_params = self.format_from_source(source)
        return f" FROM {source_sql}", source_params

    def format_from_source(self, source: Any) -> Tuple[str, tuple]:
        """Render one FROM source, parenthesising the ones that need it."""
        if isinstance(source, str):
            return self.format_identifier(source), []
        source_sql, source_params = source.to_sql()
        needs_parens = isinstance(source, (SetOperation, ValuesExpression)) and source.alias is None
        if needs_parens:
            source_sql = f"({source_sql})"
        return source_sql, source_params

    def render_openjson_expression(
        self,
        json_doc: str,
        path: Optional[str] = None,
        schema: Optional[List[Any]] = None,
        alias: Optional[str] = None,
    ) -> Tuple[str, tuple]:
        """Format an OPENJSON expression delegating to SQLServerOpenJsonExpression."""
        from ..expression.functions.openjson import OpenJsonColumn, SQLServerOpenJsonExpression

        columns: List[OpenJsonColumn] = []
        if schema:
            columns = list(schema)
        return SQLServerOpenJsonExpression(
            self, json_doc, path=path, schema=columns, alias=alias
        ).to_sql()

    def supports_system_versioning(self) -> bool:
        """Temporal table system-versioning requires SQL Server 2016+."""
        return self.version_at_least((13, 0, 0))

    def render_temporal_period_definition(self, start_column: str, end_column: str) -> Tuple[str, tuple]:
        """Format PERIOD FOR SYSTEM_TIME (start, end)."""
        from ..expression.query_parts.temporal import SQLServerTemporalPeriodDefinition

        return SQLServerTemporalPeriodDefinition(
            self, start_column, end_column
        ).to_sql()

    def render_create_temporal_table_statement(self, expr: Any) -> Tuple[str, tuple]:
        """Format CREATE TABLE with temporal options - not yet implemented."""
        raise UnsupportedFeatureError(
            self.name,
            "CREATE TABLE with temporal options",
            "Temporal table DDL is not yet implemented.",
        )

    def supports_merge_output(self) -> bool:
        """SQL Server MERGE supports an OUTPUT clause (2008+)."""
        return True

    def supports_merge_holdlock(self) -> bool:
        """SQL Server MERGE supports the WITH (HOLDLOCK) table hint (2008+)."""
        return True

    def render_merge_output_clause(
        self, columns: List[str], action_type: Optional[str] = None
    ) -> Tuple[str, tuple]:
        """Format a MERGE OUTPUT clause.

        Args:
            columns: OUTPUT columns, e.g. ``["inserted.*", "deleted.*"]``.
            action_type: Optional pseudo-column such as ``"$action"`` prepended
                to the output list.

        Returns:
            Tuple of (SQL string, params tuple), e.g.
            ``OUTPUT $action, inserted.*, deleted.*``.
        """
        parts = []
        if action_type:
            parts.append(action_type)
        parts.extend(columns)
        return f"OUTPUT {', '.join(parts)}", ()

    def supports_identity_insert(self) -> bool:
        """SQL Server supports SET IDENTITY_INSERT."""
        return True

    def render_set_identity_insert(self, table: str, on: bool) -> Tuple[str, tuple]:
        """Format SET IDENTITY_INSERT table {ON|OFF}."""
        state = "ON" if on else "OFF"
        name_sql = self.qualified_object_name(Table, table)
        return f"SET IDENTITY_INSERT {name_sql} {state}", ()

    def render_create_indexed_view_statement(self, expr: Any) -> Tuple[str, tuple]:
        """Format CREATE VIEW WITH SCHEMABINDING (indexed view) (2005+).

        SQL Server has no materialized views; the official equivalent is an
        indexed view: a ``WITH SCHEMABINDING`` view backed by a unique
        clustered index.

        SQL Syntax:
            CREATE VIEW view_name [(column_aliases)]
            WITH SCHEMABINDING AS <query>

        Args:
            expr: A ``CreateViewStatement`` whose ``query`` supplies the
                select statement.

        Returns:
            Tuple of (SQL string, params tuple).

        Raises:
            TypeError: ``expr.view`` is not a View. A table handed here would
                render as a well-formed ``CREATE VIEW`` over that table's name.
        """
        self.check_feature_support(
            "supports_indexed_view",
            "indexed views",
            "requires SQL Server 2005+.",
        )
        if not isinstance(expr.view, View):
            raise TypeError(
                f"CreateViewStatement.view must be a View, "
                f"got {type(expr.view).__name__}"
            )
        parts = ["CREATE VIEW"]
        parts.append(expr.view.to_sql()[0])

        if expr.column_aliases:
            cols = ", ".join(self.format_identifier(c) for c in expr.column_aliases)
            parts.append(f"({cols})")

        query_sql, query_params = expr.query.to_sql()
        parts.append(f"WITH SCHEMABINDING AS {query_sql}")
        return " ".join(parts), query_params

    # ========== Shared helpers ==========

    def _with_alias(self, sql: str, alias: Optional[str]) -> str:
        """Append ``AS [alias]`` to ``sql`` when an alias is present."""
        if alias:
            return f"{sql} AS {self.format_identifier(alias)}"
        return sql

    # ========== JSON Function Support ==========

    _JSON_FUNCTION_MIN_VERSION = (13, 0, 0)
    _JSON_FUNCTION_2022 = {"JSON_PATH_EXISTS", "JSON_OBJECT", "JSON_ARRAY"}
    _JSON_FUNCTION_UNSUPPORTED = {"JSON_TABLE"}

    def is_json_function_available(self, function_name: str) -> bool:
        """Check whether a JSON function is available on this server version.

        SQL Server JSON support begins with 2016 (13.0): JSON_VALUE,
        JSON_QUERY, ISJSON, JSON_MODIFY, OPENJSON. JSON_OBJECT, JSON_ARRAY
        and JSON_PATH_EXISTS require 2022 (16.0). JSON_TABLE is never
        available (SQL Server uses OPENJSON).

        This is a name lookup, not a capability switch: availability depends
        on *which* function is asked about, so it takes the name as input.
        """
        name = function_name.upper()
        if name in self._JSON_FUNCTION_UNSUPPORTED:
            return False
        if name in self._JSON_FUNCTION_2022:
            return self.version_at_least((16, 0, 0))
        return self.version_at_least(self._JSON_FUNCTION_MIN_VERSION)

    def format_json_extract_expression(self, expr: "SQLServerJSONExtractExpression") -> Tuple[str, tuple]:
        """Format a JSON extraction as JSON_VALUE (single path only).

        SQL Server's JSON_VALUE returns the scalar value at the path, already
        unquoted. Multi-path extraction has no direct T-SQL equivalent.
        """
        if expr.paths:
            raise UnsupportedFeatureError(
                self.name,
                "JSON_EXTRACT with multiple paths",
                "SQL Server's JSON_VALUE extracts a single scalar path only.",
            )
        placeholder = self.get_parameter_placeholder()
        sql = f"JSON_VALUE({expr.json_doc}, {placeholder})"
        return self._with_alias(sql, expr.alias), (expr.path,)

    def format_json_unquote_expression(self, expr: "SQLServerJSONUnquoteExpression") -> Tuple[str, tuple]:
        """Format JSON_UNQUOTE - not needed in SQL Server.

        JSON_VALUE already returns scalar values without surrounding quotes,
        so there is no T-SQL equivalent of JSON_UNQUOTE.
        """
        raise UnsupportedFeatureError(
            self.name,
            "JSON_UNQUOTE",
            "SQL Server's JSON_VALUE returns scalar values already unquoted.",
        )

    def format_json_object_expression(self, expr: "SQLServerJSONObjectExpression") -> Tuple[str, tuple]:
        """Format a JSON_OBJECT function (SQL Server 2022+).

        SQL Syntax:
            JSON_OBJECT('key1' : value1, 'key2' : value2, ...)
        """
        key_value_pairs = expr.key_value_pairs
        if not key_value_pairs:
            return self._with_alias("JSON_OBJECT()", expr.alias), ()

        parts = []
        params: List[Any] = []
        placeholder = self.get_parameter_placeholder()
        for key, value in key_value_pairs:
            parts.append(f"{placeholder} : {placeholder}")
            params.append(key)
            params.append(value)

        sql = f"JSON_OBJECT({', '.join(parts)})"
        return self._with_alias(sql, expr.alias), tuple(params)

    def format_json_array_expression(self, expr: "SQLServerJSONArrayExpression") -> Tuple[str, tuple]:
        """Format a JSON_ARRAY function (SQL Server 2022+)."""
        values = expr.values
        if not values:
            return self._with_alias("JSON_ARRAY()", expr.alias), ()
        placeholder = self.get_parameter_placeholder()
        sql = f"JSON_ARRAY({', '.join([placeholder] * len(values))})"
        return self._with_alias(sql, expr.alias), tuple(values)

    def format_json_contains_expression(self, expr: "SQLServerJSONContainsExpression") -> Tuple[str, tuple]:
        """Format a JSON containment check using OPENJSON (2016+).

        SQL Server has no JSON_CONTAINS; membership of ``candidate`` in the
        JSON array/object at ``path`` is checked with an OPENJSON predicate.
        """
        placeholder = self.get_parameter_placeholder()
        json_path = expr.path if expr.path is not None else "$"
        sql = (
            f"EXISTS (SELECT 1 FROM OPENJSON({expr.target}, {placeholder}) "
            f"WHERE value = {placeholder})"
        )
        return self._with_alias(sql, expr.alias), (json_path, expr.candidate)

    def format_json_set_expression(self, expr: "SQLServerJSONSetExpression") -> Tuple[str, tuple]:
        """Format a JSON_MODIFY function (single path-value pair only).

        SQL Server's JSON_MODIFY accepts exactly one path-value pair.
        """
        if expr.path_value_pairs:
            raise UnsupportedFeatureError(
                self.name,
                "JSON_SET with multiple path-value pairs",
                "SQL Server's JSON_MODIFY accepts a single path-value pair.",
            )
        placeholder = self.get_parameter_placeholder()
        sql = f"JSON_MODIFY({expr.json_doc}, {placeholder}, {placeholder})"
        return self._with_alias(sql, expr.alias), (expr.path, expr.value)

    def format_json_remove_expression(self, expr: "SQLServerJSONRemoveExpression") -> Tuple[str, tuple]:
        """Format a JSON property removal using JSON_MODIFY (single path only).

        SQL Server removes a property by setting it to NULL with JSON_MODIFY.
        """
        if expr.paths:
            raise UnsupportedFeatureError(
                self.name,
                "JSON_REMOVE with multiple paths",
                "SQL Server's JSON_MODIFY accepts a single path.",
            )
        placeholder = self.get_parameter_placeholder()
        sql = f"JSON_MODIFY({expr.json_doc}, {placeholder}, NULL)"
        return self._with_alias(sql, expr.alias), (expr.path,)

    def format_json_type_expression(self, expr: "SQLServerJSONTypeExpression") -> Tuple[str, tuple]:
        """Format JSON_TYPE - not supported by SQL Server."""
        raise UnsupportedFeatureError(
            self.name,
            "JSON_TYPE",
            "SQL Server has no JSON_TYPE; classify values via OPENJSON.",
        )

    def format_json_valid_expression(self, expr: "SQLServerJSONValidExpression") -> Tuple[str, tuple]:
        """Format an ISJSON function (SQL Server equivalent of JSON_VALID)."""
        sql = f"ISJSON({expr.json_val})"
        return self._with_alias(sql, expr.alias), ()

    def render_json_search(
        self, json_doc: str, search_str: str, path: Optional[str] = None, all_: bool = False
    ) -> Tuple[str, tuple]:
        """Format JSON_SEARCH - not supported by SQL Server."""
        raise UnsupportedFeatureError(
            self.name,
            "JSON_SEARCH",
            "SQL Server has no JSON_SEARCH; use OPENJSON with a LIKE predicate.",
        )

    # ========== SET Type Support ==========

    def supports_set_type(self) -> bool:
        """SQL Server has no MySQL-style SET column type."""
        return False

    def format_set_literal_expression(self, expr: "SQLServerSetLiteralExpression") -> Tuple[str, tuple]:
        """Format a comma-separated value as a bind parameter.

        SQL Server stores comma-separated values in VARCHAR columns; the
        literal is passed as a single parameter.
        """
        values = expr.values
        column_values = expr.column_values
        if len(values) > 64:
            raise ValueError("SQL Server SET approximation supports maximum 64 members")

        if column_values is not None:
            invalid_values = [v for v in values if v not in column_values]
            if invalid_values:
                raise ValueError(
                    f"Invalid SET values: {invalid_values}. Allowed values: {column_values}"
                )

        placeholder = self.get_parameter_placeholder()
        if not values:
            return self._with_alias(placeholder, expr.alias), ("",)

        sorted_values = sorted(values)
        return self._with_alias(placeholder, expr.alias), (",".join(sorted_values),)

    def _format_find_in_set_parts(self, value: str, set_column: str) -> Tuple[str, tuple]:
        """Format the comma-delimited membership predicate for one value."""
        placeholder = self.get_parameter_placeholder()
        col_sql = self.format_identifier(set_column)
        return f"(',' + {col_sql} + ',' LIKE '%,' + {placeholder} + ',%')", (value,)

    def format_find_in_set_expression(self, expr: "SQLServerFindInSetExpression") -> Tuple[str, tuple]:
        """Format a comma-separated membership check.

        SQL Server has no FIND_IN_SET; membership is checked with a LIKE
        predicate over the comma-delimited column value.
        """
        sql, params = self._format_find_in_set_parts(expr.value, expr.set_column)
        return self._with_alias(sql, expr.alias), params

    def format_set_contains_expression(self, expr: "SQLServerSetContainsExpression") -> Tuple[str, tuple]:
        """Format a set-containment predicate as AND-ed membership checks."""
        conditions = []
        params: List[str] = []
        for value in expr.values:
            condition, value_params = self._format_find_in_set_parts(value, expr.column)
            conditions.append(condition)
            params.extend(value_params)
        sql = " AND ".join(conditions)
        return self._with_alias(sql, expr.alias), tuple(params)

    # ========== Spatial Type Support ==========

    _SPATIAL_TYPES = {
        "GEOMETRY",
        "GEOGRAPHY",
        "POINT",
        "LINESTRING",
        "POLYGON",
        "MULTIPOINT",
        "MULTILINESTRING",
        "MULTIPOLYGON",
        "GEOMETRYCOLLECTION",
    }

    def is_spatial_type_available(self, type_name: str) -> bool:
        """Whether the named spatial type exists on this server version.

        SQL Server supports geometry/geography since 2008 (10.0). This is a
        name lookup for the formatters, not a capability switch: the answer
        depends on *which* type name is asked about.
        """
        return self.version_at_least((10, 0, 0)) and type_name.upper() in self._SPATIAL_TYPES

    def supports_spatial_index(self) -> bool:
        """SQL Server supports spatial indexes since 2008 (10.0)."""
        return self.version_at_least((10, 0, 0))

    def supports_geojson(self) -> bool:
        """STAsGeoJSON is not available in the installed SQL Server types assembly."""
        return False

    def format_spatial_literal_expression(self, expr: "SQLServerSpatialLiteralExpression") -> Tuple[str, tuple]:
        """Format a WKT literal using geometry::STGeomFromText."""
        return self.format_st_geom_from_text_expression(expr)

    def format_st_geom_from_text_expression(self, expr: "SQLServerSTGeomFromTextExpression") -> Tuple[str, tuple]:
        """Format a geometry::STGeomFromText call.

        SQL Server requires the SRID argument; it defaults to 0.

        SQL Syntax:
            geometry::STGeomFromText(?, ?)
        """
        placeholder = self.get_parameter_placeholder()
        srid = expr.srid if expr.srid is not None else 0
        sql = f"geometry::STGeomFromText({placeholder}, {placeholder})"
        return self._with_alias(sql, expr.alias), (expr.wkt, srid)

    def format_st_as_text_expression(self, expr: "SQLServerSTAsTextExpression") -> Tuple[str, tuple]:
        """Format a geometry STAsText method call: ``geom.STAsText()``."""
        sql = f"{expr.geom}.STAsText()"
        return self._with_alias(sql, expr.alias), ()

    def format_st_as_geo_json_expression(self, expr: "SQLServerSTAsGeoJSONExpression") -> Tuple[str, tuple]:
        """Format a geometry STAsGeoJSON method call: ``geom.STAsGeoJSON()``."""
        sql = f"{expr.geom}.STAsGeoJSON()"
        return self._with_alias(sql, expr.alias), ()

    def format_st_distance_expression(self, expr: "SQLServerSTDistanceExpression") -> Tuple[str, tuple]:
        """Format a geometry STDistance method call: ``g1.STDistance(g2)``."""
        sql = f"{expr.geom1}.STDistance({expr.geom2})"
        return self._with_alias(sql, expr.alias), ()

    def format_st_within_expression(self, expr: "SQLServerSTWithinExpression") -> Tuple[str, tuple]:
        """Format a geometry STWithin method call: ``g1.STWithin(g2)``."""
        sql = f"{expr.geom1}.STWithin({expr.geom2})"
        return self._with_alias(sql, expr.alias), ()

    def format_st_contains_expression(self, expr: "SQLServerSTContainsExpression") -> Tuple[str, tuple]:
        """Format a geometry STContains method call: ``g1.STContains(g2)``."""
        sql = f"{expr.geom1}.STContains({expr.geom2})"
        return self._with_alias(sql, expr.alias), ()

    def format_st_distance_sphere_expression(self, expr: "SQLServerSTDistanceSphereExpression") -> Tuple[str, tuple]:
        """Format a spherical distance check.

        SQL Server has no ST_Distance_Sphere; STDistance is used for the
        planar distance between the two geometries.
        """
        sql = f"{expr.geom1}.STDistance({expr.geom2})"
        return self._with_alias(sql, expr.alias), ()

    def format_st_intersects_expression(self, expr: "SQLServerSTIntersectsExpression") -> Tuple[str, tuple]:
        """Format a geometry STIntersects method call: ``g1.STIntersects(g2)``."""
        sql = f"{expr.geom1}.STIntersects({expr.geom2})"
        return self._with_alias(sql, expr.alias), ()

    def format_create_spatial_index_statement(self, expr: "SQLServerCreateSpatialIndexStatement") -> Tuple[str, tuple]:
        """Format a CREATE SPATIAL INDEX statement.

        SQL Syntax:
            CREATE SPATIAL INDEX idx ON table (column)
            WITH (BOUNDING_BOX = (0, 0, 100, 100))

        A BOUNDING_BOX is required for geometry columns.
        """
        self.check_feature_support(
            "supports_spatial_index",
            "spatial indexes",
            "requires SQL Server 2008+.",
        )
        sql = (
            f"CREATE SPATIAL INDEX "
            f"{self.qualified_object_name(Index, expr.index_name)} "
            f"ON {self.qualified_object_name(Table, expr.table_name)} "
            f"({self.format_identifier(expr.column)}) "
            f"WITH (BOUNDING_BOX = (0, 0, 100, 100))"
        )
        return sql, ()
