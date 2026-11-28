# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/introspection/test_introspection_sql_builders.py
"""Offline tests for the introspection questions, and the SQL they render.

Covers the injection hardening: every question is parameterized (``?``
placeholders) with its values kept in a separate tuple, instead of
string-interpolated. Also covers the catalog-row to ``full_type`` rebuild in
``parse_columns``: the ``-1`` (MAX) marker that the rebuild used to drop, and
the ``DATETIME_PRECISION`` parameter of ``time``/``datetime2``/
``datetimeoffset``, which it used to ignore.

Every question here is a ``QueryStatement`` over expression nodes, rendered by
the dialect (org guide §16.2). For the families core models that means the
dialect's ``format_*_query_statement`` writes the text -- the introspector only
constructs the statement; for the families only this backend has, the
statement class lives in ``expression/introspection/introspection.py`` and its formatter in
``mixins/introspection.py``, and the introspector's ``*_statement`` factory
names one. Either way what the assertions read is the *rendered* statement: the
value the caller passed became a bind parameter and no value leaked into the
text. The identifier spelling is the dialect's, so it is asserted as
``[schema].[TABLE]`` where a position matters and left free where it does not.
"""

from decimal import Decimal

import pytest

from rhosocial.activerecord.backend.expression.introspection import (
    ColumnInfoQueryStatement,
    DatabaseInfoQueryStatement,
    ForeignKeyQueryStatement,
    IndexInfoQueryStatement,
    TableListQueryStatement,
    TriggerListQueryStatement,
    ViewInfoQueryStatement,
    ViewListQueryStatement,
)
from rhosocial.activerecord.backend.expression.types import TextType
from rhosocial.activerecord.backend.impl.sqlserver.introspection.type_parser import SQLServerTypeParser
from rhosocial.activerecord.backend.introspection.types import TableType
from rhosocial.activerecord.backend.impl.sqlserver.backend import SQLServerBackend
from rhosocial.activerecord.backend.impl.sqlserver.config import SQLServerConnectionConfig
from rhosocial.activerecord.backend.impl.sqlserver.expression.types.types import (
    SQLServerImageType,
    SQLServerNVarCharType,
    SQLServerVarBinaryMaxType,
    SQLServerXmlType,
)
from rhosocial.activerecord.backend.impl.sqlserver.introspection import (
    SQLServerIntrospector,
    SQLServerStatusIntrospector,
)


def make_introspector(version=(16, 0, 0)) -> SQLServerIntrospector:
    config = SQLServerConnectionConfig(
        host="localhost",
        port=1433,
        database="master",
        username="sa",
        password="",
    )
    backend = SQLServerBackend(connection_config=config, version=version)
    introspector = SQLServerIntrospector(backend, executor=object())
    return introspector


def make_dialect():
    """The dialect the introspector renders its statements with."""
    return make_introspector()._backend.dialect


class TestBuildTableListSql:
    """The table list reads ``sys.objects``, where the kind is a letter.

    ``INFORMATION_SCHEMA.TABLES`` spelled the kind as two words and dropped
    every ``is_ms_shipped`` row, so a system table was indistinguishable from
    a user table and the CLI's ``--include-system`` flag changed nothing. The
    catalogue view carries ``sys.objects.type`` (``U``/``V``/``S``) and the
    ``is_ms_shipped`` flag, which are the two facts the question is about.
    """

    def test_default_schema_parameterized(self):
        sql, params = TableListQueryStatement(make_dialect()).to_sql()
        assert "[s].[name] = ?" in sql
        assert params == ("dbo",)
        assert "'dbo'" not in sql

    def test_kinds_are_the_catalogue_codes(self):
        sql, _ = TableListQueryStatement(make_dialect()).to_sql()
        assert "[o].[type] IN ('U', 'V')" in sql
        # System tables are ms-shipped objects: they stay out unless asked for.
        assert "[o].[is_ms_shipped] = 0" in sql
        assert "[sys].[objects] AS [o]" in sql

    def test_with_table_type_parameterized(self):
        sql, params = TableListQueryStatement(
            make_dialect(), schema="sys", table_type="BASE TABLE"
        ).to_sql()
        assert "[s].[name] = ?" in sql
        assert "[o].[type] IN ('U')" in sql
        assert params == ("sys",)
        assert "'sys'" not in sql

    def test_without_views_no_table_type(self):
        sql, params = TableListQueryStatement(
            make_dialect(), schema="dbo", include_views=False
        ).to_sql()
        assert "[o].[type] IN ('U')" in sql
        assert params == ("dbo",)

    def test_include_system_admits_the_system_kind(self):
        sql, params = TableListQueryStatement(
            make_dialect(), schema="sys", include_system=True
        ).to_sql()
        assert "[o].[type] IN ('U', 'V', 'S')" in sql
        assert "is_ms_shipped" not in sql
        assert params == ("sys",)

    def test_naming_the_system_kind_implies_include_system(self):
        """``table_type='SYSTEM TABLE'`` would otherwise filter out its own rows."""
        sql, params = TableListQueryStatement(
            make_dialect(), schema="sys", table_type="SYSTEM TABLE"
        ).to_sql()
        assert "[o].[type] IN ('S')" in sql
        assert "is_ms_shipped" not in sql
        assert params == ("sys",)

    def test_the_comment_is_joined_from_extended_properties(self):
        """SQL Server has no COMMENT clause; ``MS_Description`` is the comment."""
        sql, params = TableListQueryStatement(make_dialect(), schema="dbo").to_sql()
        assert "LEFT JOIN [sys].[extended_properties] AS [ep]" in sql
        assert "[ep].[major_id] = [o].[object_id]" in sql
        assert "[ep].[minor_id] = 0" in sql, "the object-level property, not a column's"
        assert "[ep].[name] = 'MS_Description'" in sql
        assert "CAST([ep].[value] AS NVARCHAR(4000)) AS [table_comment]" in sql
        assert params == ("dbo",), "the comment adds no parameter"


class TestParseTables:
    """``sys.objects.type`` becomes the shared table-kind vocabulary."""

    @staticmethod
    def _parse(code):
        row = {"TABLE_NAME": "t", "TABLE_TYPE": code}
        return make_introspector().parse_tables([row], "dbo")[0].table_type

    def test_user_table_is_a_base_table(self):
        assert self._parse("U") == TableType.BASE_TABLE

    def test_view_stays_a_view(self):
        assert self._parse("V") == TableType.VIEW

    def test_system_table_is_named_as_one(self):
        assert self._parse("S") == TableType.SYSTEM_TABLE

    def test_information_schema_spellings_still_parse(self):
        assert self._parse("BASE TABLE") == TableType.BASE_TABLE
        assert self._parse("VIEW") == TableType.VIEW

    def test_the_joined_comment_is_read(self):
        row = {"TABLE_NAME": "t", "TABLE_TYPE": "U", "table_comment": "what it holds"}
        assert make_introspector().parse_tables([row], "dbo")[0].comment == "what it holds"

    def test_a_table_without_a_comment_keeps_none(self):
        """The LEFT JOIN answers NULL, which is "no comment", not an empty one."""
        row = {"TABLE_NAME": "t", "TABLE_TYPE": "U", "table_comment": None}
        assert make_introspector().parse_tables([row], "dbo")[0].comment is None


class TestParseDatabaseInfo:
    """The version comes from what the server told the dialect, never a raise."""

    def test_version_is_taken_from_the_adapted_server(self):
        introspector = make_introspector(version=(16, 0, 4250))
        info = introspector.parse_database_info(
            [{"db_name": "master", "version": "16.0.4250.1", "collation": "x"}]
        )
        assert info.version == "16.0.4250"
        assert info.version_tuple == (16, 0, 4250)
        assert info.name == "master"
        assert info.collation == "x"

    def test_row_is_the_fallback_when_nothing_adapted(self):
        introspector = make_introspector()
        introspector._backend._version = None
        introspector._backend._dialect._version = None
        info = introspector.parse_database_info(
            [{"db_name": "master", "version": "16.0.4250.1"}]
        )
        assert info.version == "16.0.4250.1"
        assert info.version_tuple == (16, 0, 4250)

    def test_unknown_version_is_spelled_out(self):
        introspector = make_introspector()
        introspector._backend._version = None
        introspector._backend._dialect._version = None
        info = introspector.parse_database_info([])
        assert info.version == "unknown"
        assert info.version_tuple == (0, 0, 0)

    def test_a_statement_answering_no_size_reports_none(self):
        info = make_introspector().parse_database_info([{"db_name": "master"}])
        assert info.table_count is None
        assert info.size_bytes is None


class TestBuildColumnInfoSql:
    def test_parameterized(self):
        sql, params = ColumnInfoQueryStatement(
            make_dialect(), "users", schema="dbo"
        ).to_sql()
        assert "[TABLE_SCHEMA] = ?" in sql
        assert "[TABLE_NAME] = ?" in sql
        assert params == ("dbo", "users")

    def test_selects_datetime_precision(self):
        """The temporal parameter lives only in ``DATETIME_PRECISION``."""
        sql, _ = ColumnInfoQueryStatement(make_dialect(), "users", schema="dbo").to_sql()
        assert "DATETIME_PRECISION" in sql

    def test_identity_flag_rides_the_column(self):
        """``COLUMNPROPERTY(..., 'IsIdentity')`` keeps its alias in the node."""
        sql, _ = ColumnInfoQueryStatement(make_dialect(), "users", schema="dbo").to_sql()
        assert "COLUMNPROPERTY" in sql
        assert "IS_IDENTITY" in sql
        assert "IsIdentity" in sql

    def test_the_comment_is_joined_through_sys_columns(self):
        """The property is keyed by the object id and the column id.

        ``INFORMATION_SCHEMA.COLUMNS`` carries neither, so ``sys.columns`` is
        joined to reach them; both joins are LEFT so a column without a
        description keeps its row.
        """
        sql, params = ColumnInfoQueryStatement(
            make_dialect(), "users", schema="dbo"
        ).to_sql()
        assert "LEFT JOIN [sys].[columns] AS [sc]" in sql
        assert "[sc].[object_id] = OBJECT_ID(" in sql
        assert "[sc].[name] = [c].[COLUMN_NAME]" in sql
        assert "LEFT JOIN [sys].[extended_properties] AS [epc]" in sql
        assert "[epc].[minor_id] = [sc].[column_id]" in sql
        assert "CAST([epc].[value] AS NVARCHAR(4000)) AS [column_comment]" in sql
        assert params == ("dbo", "users"), "the comment adds no parameter"


class TestBuildPrimaryKeySql:
    def test_parameterized(self):
        introspector = make_introspector()
        sql, params = introspector.primary_key_statement(table_name="users", schema="dbo").to_sql()
        assert "[TABLE_SCHEMA] = ?" in sql
        assert "[TABLE_NAME] = ?" in sql
        assert params == ("dbo", "users")
        assert "'PRIMARY KEY'" in sql, "the constraint kind is part of the question"


class TestBuildIndexInfoSql:
    def test_parameterized(self):
        sql, params = IndexInfoQueryStatement(
            make_dialect(), "users", schema="dbo"
        ).to_sql()
        assert "[s].[name] = ?" in sql
        assert "[t].[name] = ?" in sql
        assert params == ("dbo", "users")


class TestBuildForeignKeySql:
    def test_parameterized(self):
        sql, params = ForeignKeyQueryStatement(
            make_dialect(), "users", schema="dbo"
        ).to_sql()
        assert "[s].[name] = ?" in sql
        assert "[t].[name] = ?" in sql
        assert params == ("dbo", "users")


class TestBuildViewListSql:
    def test_parameterized(self):
        sql, params = ViewListQueryStatement(make_dialect(), schema="dbo").to_sql()
        assert "[TABLE_SCHEMA] = ?" in sql
        assert params == ("dbo",)

    def test_list_projects_the_definition_it_used_to_drop(self):
        """The list answers the same two facts as the single-view question.

        It used to project ``TABLE_NAME`` alone, so every listed view carried
        ``definition = null`` while the single-view statement had always
        selected it.
        """
        sql, params = ViewListQueryStatement(make_dialect(), schema="dbo").to_sql()
        assert "[VIEW_DEFINITION] AS [definition]" in sql
        assert "[IS_UPDATABLE]" in sql
        assert params == ("dbo",), "the definition adds no parameter"


class TestParseViews:
    """The list parser reads what the list statement projects."""

    def test_definition_and_updatability_are_read(self):
        views = make_introspector().parse_views(
            [
                {
                    "view_name": "v1",
                    "definition": "CREATE VIEW v1 AS SELECT 1",
                    "IS_UPDATABLE": "YES",
                },
                {
                    "view_name": "v2",
                    "definition": "CREATE VIEW v2 AS SELECT 2",
                    "IS_UPDATABLE": "NO",
                },
            ],
            "dbo",
        )
        assert views[0].definition == "CREATE VIEW v1 AS SELECT 1"
        assert views[0].is_updatable is True
        assert views[1].is_updatable is False

    def test_a_withheld_definition_stays_none(self):
        """``VIEW_DEFINITION`` is NULL when the caller may not read the text."""
        views = make_introspector().parse_views(
            [{"view_name": "v1", "definition": None, "IS_UPDATABLE": "NO"}], "dbo"
        )
        assert views[0].definition is None
        assert views[0].schema == "dbo"


class TestBuildViewInfoSql:
    def test_parameterized(self):
        sql, params = ViewInfoQueryStatement(
            make_dialect(), "active_users", schema="dbo"
        ).to_sql()
        assert "[TABLE_SCHEMA] = ?" in sql
        assert "[TABLE_NAME] = ?" in sql
        assert params == ("dbo", "active_users")


class TestBuildTriggerListSql:
    def test_with_table_name_parameterized(self):
        sql, params = TriggerListQueryStatement(
            make_dialect(), schema="dbo", table_name="orders"
        ).to_sql()
        assert "[s].[name] = ? AND [t].[name] = ?" in sql
        assert params == ("dbo", "orders")

    def test_without_table_name(self):
        sql, params = TriggerListQueryStatement(make_dialect(), schema="dbo").to_sql()
        assert "[t].[name] = ?" not in sql
        assert params == ("dbo",)

    def test_events_are_joined_from_the_trigger_events_view(self):
        """The events are not a column of ``sys.triggers``; they need a join."""
        sql, params = TriggerListQueryStatement(make_dialect(), schema="dbo").to_sql()
        assert "[sys].[trigger_events] AS [te]" in sql
        assert "LEFT JOIN" in sql
        assert "[te].[type_desc] AS [event]" in sql
        # Ordered by trigger, then event, so a trigger's rows are contiguous.
        assert sql.endswith("ORDER BY [tr].[name], [te].[type_desc]")
        assert params == ("dbo",), "the join adds no parameter"


class TestParseTriggers:
    """The one-row-per-event answer is folded back into one row per trigger."""

    @staticmethod
    def _row(**overrides):
        row = {
            "trigger_name": "trg",
            "table_name": "t",
            "is_disabled": 0,
            "is_instead_of_trigger": 0,
            "event": "INSERT",
            "definition": "CREATE TRIGGER trg ON t AFTER INSERT AS SELECT 1",
        }
        row.update(overrides)
        return row

    def test_events_are_collected_per_trigger_in_order(self):
        triggers = make_introspector().parse_triggers(
            [
                self._row(event="DELETE"),
                self._row(event="INSERT"),
                self._row(event="UPDATE"),
                self._row(trigger_name="other", event="INSERT"),
            ],
            "dbo",
        )
        assert [t.name for t in triggers] == ["trg", "other"]
        assert triggers[0].events == ["DELETE", "INSERT", "UPDATE"]
        assert triggers[1].events == ["INSERT"]

    def test_status_follows_is_disabled(self):
        trigger = make_introspector().parse_triggers([self._row()], "dbo")[0]
        assert trigger.status == "ENABLED"
        disabled = make_introspector().parse_triggers(
            [self._row(is_disabled=1)], "dbo"
        )[0]
        assert disabled.status == "DISABLED"

    def test_a_trigger_with_no_event_row_keeps_an_empty_list(self):
        """The LEFT JOIN answers NULL, which is not an event."""
        trigger = make_introspector().parse_triggers([self._row(event=None)], "dbo")[0]
        assert trigger.events == []

    def test_timing_and_definition_still_read(self):
        trigger = make_introspector().parse_triggers(
            [self._row(is_instead_of_trigger=1, event="DELETE")], "dbo"
        )[0]
        assert trigger.timing == "INSTEAD OF"
        assert trigger.table_name == "t"
        assert trigger.definition.startswith("CREATE TRIGGER")


class TestBuildDatabaseInfoSql:
    def test_returns_sql(self):
        sql, params = DatabaseInfoQueryStatement(make_dialect()).to_sql()
        assert "DB_NAME()" in sql
        assert "SERVERPROPERTY('ProductVersion')" in sql
        assert params == ()


class TestBuildSchemaListSql:
    def test_owner_resolved_by_principal_id_not_name(self):
        introspector = make_introspector()
        sql, params = introspector.schema_list_statement().to_sql()
        assert sql == (
            "SELECT [s].[schema_id], [s].[name] AS [schema_name], "
            "[p].[name] AS [owner] FROM [sys].[schemas] AS [s] "
            "LEFT JOIN [sys].[database_principals] AS [p] "
            "ON [s].[principal_id] = [p].[principal_id] ORDER BY [s].[name]"
        )
        # The keep of a schema whose principal was dropped is why the join to
        # the principal is a LEFT JOIN rather than an inner one.
        assert "LEFT JOIN" in sql
        assert params == ()

    def test_dangling_principal_row_still_a_schema(self):
        """A NULL owner parses to None, the row survives (mirrors the join)."""
        introspector = make_introspector()
        schemas = introspector.parse_schemas(
            [{"schema_id": 5, "schema_name": "orphan", "owner": None}]
        )
        assert schemas[0].owner is None
        assert schemas[0].schema_id == 5


class TestBuildExtendedPropertyListSql:
    def test_every_filter_is_a_bind_parameter(self):
        introspector = make_introspector()
        sql, params = introspector.extended_property_list_statement(
            major_id=123, minor_id=1, class_name="OBJECT_OR_COLUMN", schema="dbo"
        ).to_sql()
        assert params == (123, "OBJECT_OR_COLUMN", 1, "dbo")
        assert "'dbo'" not in sql and "'OBJECT_OR_COLUMN'" not in sql
        assert "[ep].[major_id] = ?" in sql
        assert "[ep].[class_desc] = ?" in sql
        assert "[ep].[minor_id] = ?" in sql
        assert "[s].[name] = ?" in sql

    def test_value_cast_off_the_sql_variant(self):
        """``value`` is sql_variant, which the driver cannot fetch (HY106)."""
        introspector = make_introspector()
        sql, params = introspector.extended_property_list_statement(
            major_id=123, minor_id=None, class_name="OBJECT_OR_COLUMN", schema=None
        ).to_sql()
        assert "CAST([ep].[value] AS NVARCHAR(4000)) AS [property_value]" in sql
        # No minor_id, no schema: two predicates only.
        assert params == (123, "OBJECT_OR_COLUMN")

    def test_unknown_class_refused_before_the_query(self):
        introspector = make_introspector()
        for bad in ("", "MS_Description", "object_or_column"):
            # The refusal is the formatter's -- it happens when the statement
            # is rendered, before anything reaches the server.
            with pytest.raises(ValueError):
                introspector.extended_property_list_statement(
                    major_id=123, minor_id=None, class_name=bad, schema=None
                ).to_sql()

    def test_schema_only_narrows_object_scoped_classes(self):
        introspector = make_introspector()
        # INDEX is object-scoped (a major_id in sys.objects space)...
        introspector.extended_property_list_statement(
            major_id=1, minor_id=None, class_name="INDEX", schema="dbo"
        ).to_sql()
        # ...but DATABASE/SCHEMA properties have no object to narrow by.
        with pytest.raises(ValueError):
            introspector.extended_property_list_statement(
                major_id=1, minor_id=None, class_name="DATABASE", schema="dbo"
            ).to_sql()
        with pytest.raises(ValueError):
            introspector.extended_property_list_statement(
                major_id=1, minor_id=None, class_name="SCHEMA", schema="dbo"
            ).to_sql()

    def test_public_manager_refuses_at_the_same_point(self):
        """``list_extended_properties`` is where the refusal is observed."""
        introspector = make_introspector()
        with pytest.raises(ValueError, match="unknown extended-property class"):
            introspector.list_extended_properties(123, class_name="MS_Description")
        with pytest.raises(ValueError, match="object-scoped extended properties"):
            introspector.list_extended_properties(1, class_name="DATABASE", schema="dbo")

    def test_a_table_name_resolves_the_id_in_the_same_query(self):
        """The named selection joins ``sys.tables``/``sys.schemas`` itself.

        That is what makes the CLI's ``extended-properties users`` one query
        rather than "find the object id, then read the properties".
        """
        introspector = make_introspector()
        sql, params = introspector.extended_property_list_statement(
            table_name="users", schema="dbo"
        ).to_sql()
        assert "[sys].[extended_properties] AS [ep]" in sql
        assert "[sys].[tables] AS [t]" in sql
        assert "[sys].[schemas] AS [s]" in sql
        assert "[t].[object_id]" in sql and "[ep].[major_id]" in sql
        assert "CAST([ep].[value] AS NVARCHAR(4000)) AS [property_value]" in sql
        # The name and schema are the caller's, so they stay bound; the
        # class is part of the question, so it stays an inline literal.
        assert params == ("OBJECT_OR_COLUMN", "users", "dbo")
        assert "'users'" not in sql and "'dbo'" not in sql

    def test_a_table_name_defaults_the_schema(self):
        sql, params = make_introspector().extended_property_list_statement(
            table_name="users"
        ).to_sql()
        assert params == ("OBJECT_OR_COLUMN", "users", "dbo")

    def test_a_table_name_only_names_object_or_column_properties(self):
        introspector = make_introspector()
        with pytest.raises(ValueError, match="a table name only names OBJECT_OR_COLUMN"):
            introspector.extended_property_list_statement(
                table_name="users", class_name="INDEX"
            ).to_sql()

    def test_exactly_one_of_id_and_table_name(self):
        introspector = make_introspector()
        with pytest.raises(ValueError, match="exactly one of"):
            introspector.extended_property_list_statement()
        with pytest.raises(ValueError, match="exactly one of"):
            introspector.extended_property_list_statement(
                major_id=1, table_name="users"
            )


class TestBuildRoutineListSql:
    def test_procedures_ask_for_p_and_pc(self):
        introspector = make_introspector()
        sql, params = introspector.procedure_list_statement(schema=None).to_sql()
        assert "[o].[type] IN ('P', 'PC')" in sql
        assert params == ("dbo",)

    def test_functions_ask_for_the_five_codes(self):
        introspector = make_introspector()
        sql, params = introspector.function_list_statement(schema=None).to_sql()
        assert "[o].[type] IN ('FN', 'IF', 'TF', 'FS', 'FT')" in sql
        assert params == ("dbo",)

    def test_explicit_schema_is_a_parameter(self):
        introspector = make_introspector()
        sql, params = introspector.procedure_list_statement(schema="sales").to_sql()
        assert "[s].[name] = ?" in sql
        assert "'sales'" not in sql
        assert params == ("sales",)

    def test_procedures_and_functions_differ_only_in_codes(self):
        introspector = make_introspector()
        procs, _ = introspector.procedure_list_statement(schema="dbo").to_sql()
        fns, _ = introspector.function_list_statement(schema="dbo").to_sql()
        assert procs.replace("IN ('P', 'PC')", "") == fns.replace(
            "IN ('FN', 'IF', 'TF', 'FS', 'FT')", ""
        )


class TestBuildSequenceListSql:
    def test_sql_variant_columns_are_cast_to_text(self):
        introspector = make_introspector()
        sql, params = introspector.sequence_list_statement(schema=None).to_sql()
        for column in (
            "start_value",
            "increment",
            "minimum_value",
            "maximum_value",
            "current_value",
        ):
            assert f"CAST([q].[{column}] AS NVARCHAR(64)) AS [{column}]" in sql
        assert "CAST([q].[cache_size] AS BIGINT) AS [cache_size]" in sql
        assert "TYPE_NAME([q].[user_type_id]) AS [data_type]" in sql
        assert params == ("dbo",)

    def test_explicit_schema_is_a_parameter(self):
        introspector = make_introspector()
        sql, params = introspector.sequence_list_statement(schema="sales").to_sql()
        assert "[s].[name] = ?" in sql
        assert "'sales'" not in sql
        assert params == ("sales",)


class TestParseExtraTypes:
    """The parsers read the aliases the builders above project."""

    @staticmethod
    def _routine(**overrides):
        row = {
            "routine_name": "usp_x",
            "schema_name": "dbo",
            "type_code": " P ",
            "type_desc": "SQL_STORED_PROCEDURE",
            "created_at": None,
            "modified_at": None,
            "is_ms_shipped": 0,
            **overrides,
        }
        return make_introspector().parse_routines([row])[0]

    def test_routine_type_code_stripped_and_flagged(self):
        routine = self._routine()
        assert routine.type_code == "P"
        assert routine.name == "usp_x"
        assert routine.schema == "dbo"
        # ``is_ms_shipped`` arrives as the driver's int.
        assert routine.is_ms_shipped is False
        assert self._routine(is_ms_shipped=1).is_ms_shipped is True

    def test_sequence_values_read_back_as_exact_numbers(self):
        introspector = make_introspector()
        row = {
            "sequence_name": "seq",
            "schema_name": "dbo",
            "data_type": "bigint",
            "start_value": "5",
            "increment": "2",
            "minimum_value": "1",
            "maximum_value": "9223372036854775807",
            "current_value": None,
            "is_cycling": 0,
            "is_cached": 1,
            "cache_size": 50,
        }
        seq = introspector.parse_sequences([row])[0]
        assert seq.start_value == Decimal("5")
        assert seq.increment == Decimal("2")
        assert seq.maximum_value == Decimal("9223372036854775807")
        # An unstarted sequence has no current_value, and it stays None.
        assert seq.current_value is None
        assert seq.is_cached is True and seq.is_cycling is False
        assert seq.cache_size == 50

    def test_unparseable_sequence_value_degrades_to_none(self):
        introspector = make_introspector()
        rows = [
            {"sequence_name": "seq", "start_value": "not-a-number"},
            {"sequence_name": "seq", "cache_size": None},
        ]
        parsed = introspector.parse_sequences(rows)
        assert parsed[0].start_value is None
        assert parsed[0].cache_size is None

    def test_null_extended_property_value_stays_none(self):
        introspector = make_introspector()
        row = {
            "class_id": 1,
            "class_name": "OBJECT_OR_COLUMN",
            "major_id": 77,
            "minor_id": 0,
            "property_name": "MS_Description",
            "property_value": None,
        }
        prop = introspector.parse_extended_properties([row])[0]
        # A property set to NULL is a value, not a missing row.
        assert prop.value is None
        assert prop.name == "MS_Description"
        assert (prop.class_id, prop.major_id, prop.minor_id) == (1, 77, 0)


def make_status_introspector(version=(16, 0, 0)) -> SQLServerStatusIntrospector:
    config = SQLServerConnectionConfig(
        host="localhost",
        port=1433,
        database="master",
        username="sa",
        password="",
    )
    backend = SQLServerBackend(connection_config=config, version=version)
    return SQLServerStatusIntrospector(backend)


class TestStatusQueries:
    """The status queries are nodes too, and the caps they used are version-gated.

    Each row shape here is the contract the parsers above read: the aliases in
    the projection are what ``row["counter_name"]`` and friends look up, so a
    rename here would silently empty a status report rather than fail.
    """

    def test_version_query_asks_the_engine(self):
        sql, params = make_status_introspector()._version_sql()
        assert sql == "SELECT CAST(SERVERPROPERTY('ProductVersion') AS NVARCHAR(128))"
        assert params == ()

    def test_configuration_projection_and_aliases(self):
        sql, params = make_status_introspector()._configuration_sql()
        assert "[value_in_use]" in sql and "AS [value_in_use]" in sql
        assert "FROM [sys].[configurations]" in sql
        assert "ORDER BY [name]" in sql
        assert params == ()

    def test_performance_cap_is_pagination_not_top(self):
        sql, _ = make_status_introspector()._performance_metrics_sql(50)
        assert "OFFSET 0 ROWS FETCH NEXT 50 ROWS ONLY" in sql
        assert "TOP 50" not in sql
        assert "ORDER BY [cntr_value] DESC" in sql
        # The cap precedes the ORDER BY it depends on, so the ordering the
        # old TOP 50 relied on for "busiest first" is still what is asked for.

    def test_performance_cap_dropped_before_2012(self):
        """``OFFSET/FETCH`` arrived in 2012; older servers read every counter."""
        introspector = make_status_introspector(version=(10, 0, 0))
        assert introspector._performance_metrics_limit() is None
        sql, _ = introspector._performance_metrics_sql(None)
        assert "OFFSET" not in sql
        assert "ORDER BY [cntr_value] DESC" in sql

    def test_performance_cap_kept_from_2012(self):
        assert make_status_introspector(version=(11, 0, 0))._performance_metrics_limit() == 50

    def test_connection_info_halves_are_subqueries(self):
        sql, params = make_status_introspector()._connection_info_sql()
        assert "(SELECT COUNT(*) FROM [sys].[dm_exec_connections]) AS [active]" in sql
        assert "AS [max_conn]" in sql
        assert params == (), "the setting name is part of the question"

    def test_storage_sums_the_page_units(self):
        sql, params = make_status_introspector()._storage_info_sql()
        assert sql == (
            "SELECT SUM([size] * 8 * 1024) AS [total_bytes] "
            "FROM [sys].[master_files] WHERE [database_id] > 0"
        )
        assert params == ()

    def test_database_list_groups_and_orders_by_name(self):
        sql, params = make_status_introspector()._database_list_sql()
        assert "LEFT JOIN [sys].[master_files] AS [mf]" in sql
        assert "GROUP BY [d].[name]" in sql
        assert "ORDER BY [d].[name]" in sql
        assert params == ()

    def test_user_list_filters_login_types(self):
        sql, params = make_status_introspector()._user_list_sql()
        assert "[type] IN ('S', 'U', 'G')" in sql
        assert params == ()

    def test_session_info_keeps_the_niladic_login_name_unquoted(self):
        """``SYSTEM_USER`` is the value function, not a column to look up."""
        sql, params = make_status_introspector()._session_info_sql()
        assert sql.startswith("SELECT SYSTEM_USER AS [session_user]")
        assert "CONNECTIONPROPERTY('net_transport')" in sql
        assert params == ()


class TestParseColumnComment:
    """The ``column_comment`` the joined property adds reaches ``ColumnInfo``."""

    @staticmethod
    def _parse_one(**catalog):
        row = {
            "COLUMN_NAME": "col",
            "DATA_TYPE": "int",
            "ORDINAL_POSITION": 1,
            "IS_NULLABLE": "YES",
            **catalog,
        }
        return make_introspector().parse_columns([row], "t", "dbo")[0]

    def test_a_column_comment_is_read(self):
        assert self._parse_one(column_comment="what it means").comment == "what it means"

    def test_a_column_without_a_comment_keeps_none(self):
        assert self._parse_one(column_comment=None).comment is None
        assert self._parse_one().comment is None


class TestParseColumnsFullTypeRebuild:
    """Offline tests for the ``full_type`` rebuild in ``parse_columns``.

    ``INFORMATION_SCHEMA.COLUMNS.CHARACTER_MAXIMUM_LENGTH`` reports ``-1``
    for the MAX-capable declarations.  The rebuild used to skip any
    non-positive length, so ``NVARCHAR(MAX)`` came back as the bare word and
    re-read as the declared default width (``NVARCHAR(255)``): a phantom
    diff against a declared ``NVARCHAR(MAX)``, and a missed change against
    a real ``NVARCHAR(255)``.
    """

    @staticmethod
    def _parse_one(data_type: str, **catalog):
        row = {
            "COLUMN_NAME": "col",
            "DATA_TYPE": data_type,
            "ORDINAL_POSITION": 1,
            "IS_NULLABLE": "YES",
            **catalog,
        }
        introspector = make_introspector()
        return introspector.parse_columns([row], "t", "dbo")[0]

    def test_nvarchar_max_marker_rebuilds_to_max(self):
        dialect = make_introspector()._backend.dialect
        col = self._parse_one("nvarchar", CHARACTER_MAXIMUM_LENGTH=-1)
        assert col.data_type_full == "nvarchar(MAX)"
        assert isinstance(col.parsed_data_type, TextType)
        # Declared ``NVARCHAR(MAX)`` (TextType) and the introspected column
        # now agree, so the phantom diff is gone...
        assert col.parsed_data_type == TextType(dialect)
        assert col.parsed_data_type == SQLServerTypeParser(dialect).parse("NVARCHAR(MAX)")
        # ...and a MAX column no longer compares equal to a sized one.
        assert col.parsed_data_type != SQLServerNVarCharType(dialect, length=255)
        assert col.parsed_data_type != SQLServerTypeParser(dialect).parse("NVARCHAR(255)")

    def test_varchar_max_marker_rebuilds_to_max(self):
        dialect = make_introspector()._backend.dialect
        col = self._parse_one("varchar", CHARACTER_MAXIMUM_LENGTH=-1)
        assert col.data_type_full == "varchar(MAX)"
        assert isinstance(col.parsed_data_type, TextType)
        assert col.parsed_data_type == TextType(dialect)
        assert col.parsed_data_type != SQLServerTypeParser(dialect).parse("VARCHAR(255)")

    def test_varbinary_max_marker_rebuilds_to_max_type(self):
        col = self._parse_one("varbinary", CHARACTER_MAXIMUM_LENGTH=-1)
        assert col.data_type_full == "varbinary(MAX)"
        assert isinstance(col.parsed_data_type, SQLServerVarBinaryMaxType)

    def test_introspected_max_differs_from_introspected_255(self):
        """The missed-change half: MAX and 255 must not compare equal."""
        sized = self._parse_one("nvarchar", CHARACTER_MAXIMUM_LENGTH=255)
        maxed = self._parse_one("nvarchar", CHARACTER_MAXIMUM_LENGTH=-1)
        assert sized.data_type_full == "nvarchar(255)"
        assert sized.parsed_data_type != maxed.parsed_data_type

    def test_sized_column_rebuild_unchanged(self):
        col = self._parse_one("nvarchar", CHARACTER_MAXIMUM_LENGTH=30)
        assert col.data_type_full == "nvarchar(30)"
        assert isinstance(col.parsed_data_type, SQLServerNVarCharType)
        assert col.parsed_data_type.length == 30

    def test_legacy_lob_and_xml_marker_handling_unchanged(self):
        # text/ntext/image report their own maximum rather than -1...
        text = self._parse_one("text", CHARACTER_MAXIMUM_LENGTH=2147483647)
        assert text.data_type_full == "text(2147483647)"
        assert isinstance(text.parsed_data_type, TextType)
        ntext = self._parse_one("ntext", CHARACTER_MAXIMUM_LENGTH=1073741823)
        assert ntext.data_type_full == "ntext(1073741823)"
        assert isinstance(ntext.parsed_data_type, TextType)
        image = self._parse_one("image", CHARACTER_MAXIMUM_LENGTH=2147483647)
        assert image.data_type_full == "image(2147483647)"
        assert isinstance(image.parsed_data_type, SQLServerImageType)
        # ...and xml takes no length argument, so a -1 marker stays bare.
        xml = self._parse_one("xml", CHARACTER_MAXIMUM_LENGTH=-1)
        assert xml.data_type_full == "xml"
        assert isinstance(xml.parsed_data_type, SQLServerXmlType)


class TestParseColumnsDatetimePrecision:
    """Offline tests for the ``DATETIME_PRECISION`` rebuild in ``parse_columns``.

    Appendix F.4-1..3: the three temporal types that carry a
    fractional-seconds precision report it only in ``DATETIME_PRECISION``
    (their ``NUMERIC_PRECISION`` is NULL), and the rebuild used not to read
    it at all: ``time(3)`` came back bare and re-read as the default
    precision, while ``time(0)`` and ``time(7)`` folded into the very same
    bare type.  The catalog answers, measured live and identical on SQL
    Server 2019 (15.0.4465.1), 2022 (16.0.4250.1) and 2025 (17.0.4035.5):

        bare time/datetime2/datetimeoffset -> 7
        (0)                                -> 0
        (3)                                -> 3
        (7)                                -> 7

    So the rebuild emits ``(n)`` only when ``n`` differs from the server
    default ``7``, and rebuilds the bare word at the default — which is also
    what the server reports for an explicit ``(7)``, a declaration it cannot
    tell apart from the bare word.
    """

    PRECISIONED = ("time", "datetime2", "datetimeoffset")

    @staticmethod
    def _parse_one(data_type: str, dt_precision):
        row = {
            "COLUMN_NAME": "col",
            "DATA_TYPE": data_type,
            "ORDINAL_POSITION": 1,
            "IS_NULLABLE": "YES",
            "DATETIME_PRECISION": dt_precision,
        }
        introspector = make_introspector()
        return introspector.parse_columns([row], "t", "dbo")[0]

    def test_explicit_precision_rebuilds_and_matches_declared(self):
        dialect = make_introspector()._backend.dialect
        for word in self.PRECISIONED:
            col = self._parse_one(word, 3)
            assert col.data_type_full == f"{word}(3)"
            assert col.parsed_data_type == SQLServerTypeParser(dialect).parse(f"{word}(3)")

    def test_zero_precision_is_rebuilt(self):
        dialect = make_introspector()._backend.dialect
        for word in self.PRECISIONED:
            col = self._parse_one(word, 0)
            assert col.data_type_full == f"{word}(0)"
            assert col.parsed_data_type == SQLServerTypeParser(dialect).parse(f"{word}(0)")

    def test_server_default_precision_stays_bare(self):
        dialect = make_introspector()._backend.dialect
        for word in self.PRECISIONED:
            col = self._parse_one(word, 7)
            assert col.data_type_full == word
            assert col.parsed_data_type == SQLServerTypeParser(dialect).parse(word)

    def test_missing_catalog_precision_stays_bare(self):
        # Defensive: a row without the field rebuilds exactly as before.
        for word in self.PRECISIONED:
            col = self._parse_one(word, None)
            assert col.data_type_full == word

    def test_missed_change_between_zero_and_default_is_closed(self):
        zero = self._parse_one("time", 0)
        three = self._parse_one("time", 3)
        default = self._parse_one("time", 7)
        assert zero.parsed_data_type != default.parsed_data_type
        assert three.parsed_data_type != default.parsed_data_type

    def test_legacy_datetime_aliases_keep_their_bare_path(self):
        """``datetime`` (dtprec 3) and ``smalldatetime`` (dtprec 0) are fixed
        legacy aliases folded into the ``DATETIME2`` concept; the rebuild
        leaves them bare rather than inventing a parameter their grammar does
        not have."""
        dialect = make_introspector()._backend.dialect
        dt = self._parse_one("datetime", 3)
        assert dt.data_type_full == "datetime"
        assert dt.parsed_data_type == SQLServerTypeParser(dialect).parse("datetime")
        sdt = self._parse_one("smalldatetime", 0)
        assert sdt.data_type_full == "smalldatetime"
        assert sdt.parsed_data_type == SQLServerTypeParser(dialect).parse("smalldatetime")

class TestTableStorageSlots:
    """The per-table storage projection, and what a view answers.

    `sys.dm_db_partition_stats` holds one row per partition per index; the
    listing reads it as three scalar subqueries rather than a GROUP BY so a
    view -- which has no partition rows -- stays on the list with every
    storage slot `None` instead of vanishing from it.
    """

    def _listing_sql(self, **kwargs) -> str:
        introspector = make_introspector()
        stmt = TableListQueryStatement(introspector._backend.dialect, **kwargs)
        return introspector._backend.dialect.format_table_list_query_statement(stmt)[0]

    def test_probe_answers_true(self):
        dialect = make_introspector()._backend.dialect
        assert dialect.supports_table_storage_introspection() is True

    def test_storage_slots_ride_the_table_listing(self):
        sql = self._listing_sql()
        assert sql.count("[sys].[dm_db_partition_stats]") == 3
        assert "AS [size_bytes]" in sql
        assert "AS [data_size_bytes]" in sql
        assert "AS [index_size_bytes]" in sql

    def test_the_split_buckets_are_the_engine_s_own_partitions(self):
        sql = self._listing_sql()
        # index_id 0 (a heap) or 1 (a clustered index) is the table's own storage
        assert "[ps].[index_id] IN (0, 1)" in sql
        # everything above 1 is a nonclustered index's
        assert "[ps].[index_id] > 1" in sql
        # SQL Server pages are 8 KiB with no configuration switch
        assert "* 8192 AS [size_bytes]" in sql

    def test_schema_stays_a_bind_parameter(self):
        introspector = make_introspector()
        stmt = TableListQueryStatement(introspector._backend.dialect, schema="sales")
        _, params = introspector._backend.dialect.format_table_list_query_statement(stmt)
        assert params == ("sales",)

    def test_view_rows_keep_empty_storage_slots(self):
        """A view has no partitions: the subquery answers NULL, the slots stay
        None -- "storage this engine does not track for this object" rather
        than zero."""
        introspector = make_introspector()
        rows = [
            {"TABLE_NAME": "t", "TABLE_TYPE": "U", "size_bytes": 24576,
             "data_size_bytes": 20480, "index_size_bytes": 4096},
            {"TABLE_NAME": "v", "TABLE_TYPE": "V"},
        ]
        by_name = {t.name: t for t in introspector.parse_tables(rows, "dbo")}
        assert by_name["t"].size_bytes == 24576
        assert by_name["t"].data_size_bytes == 20480
        assert by_name["t"].index_size_bytes == 4096
        view = by_name["v"]
        assert view.size_bytes is None
        assert view.data_size_bytes is None
        assert view.index_size_bytes is None

class TestSequenceProjection:
    """The own class keeps the full semantics; to_core carries the minimum."""

    def test_every_common_field_projects(self):
        from decimal import Decimal

        from rhosocial.activerecord.backend.impl.sqlserver.introspection.types import (
            SQLServerSequenceInfo,
        )

        own = SQLServerSequenceInfo(
            name="seq_a",
            schema="sales",
            data_type="bigint",
            start_value=Decimal("10"),
            increment=Decimal("5"),
            minimum_value=Decimal("1"),
            maximum_value=Decimal("1000"),
            current_value=Decimal("120"),
            is_cycling=True,
            cache_size=50,
        )
        core = own.to_core()
        assert core.name == "seq_a"
        assert core.schema == "sales"
        assert core.data_type == "bigint"
        assert core.start_value == 10
        assert core.increment == 5
        assert core.minimum_value == 1
        assert core.maximum_value == 1000
        assert core.cycle is True
        assert core.cache_size == 50
        assert core.last_value == 120

    def test_non_integral_sequence_stays_complete_on_the_own_class(self):
        """A sequence declared on decimal(10,2) has a non-integral increment:
        the common minimum's integer field holds None for it, and the exact
        Decimal stays where it is answerable -- on this class."""
        from decimal import Decimal

        from rhosocial.activerecord.backend.impl.sqlserver.introspection.types import (
            SQLServerSequenceInfo,
        )

        own = SQLServerSequenceInfo(name="seq_p", increment=Decimal("0.5"))
        core = own.to_core()
        assert core.increment is None
        assert own.increment == Decimal("0.5")

    def test_unset_fields_project_as_none(self):
        from rhosocial.activerecord.backend.impl.sqlserver.introspection.types import (
            SQLServerSequenceInfo,
        )

        core = SQLServerSequenceInfo(name="seq_b").to_core()
        assert core.cycle is False
        assert core.start_value is None
        assert core.last_value is None
