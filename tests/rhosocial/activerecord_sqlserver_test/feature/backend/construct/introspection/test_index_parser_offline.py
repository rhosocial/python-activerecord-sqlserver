# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/introspection/test_index_parser_offline.py
"""Offline tests for the index answer, INCLUDE columns included.

``sys.index_columns`` answers one row per column of an index, and an INCLUDE
column is a row of its own: ``key_ordinal`` is 0 because it is not a key
column, and ``is_included_column`` is the flag that says so. Folding that
answer into one record per index therefore has two things to get right that
the catalogue does not spell out -- where the INCLUDE rows go, and what their
ordinal means -- and both were wrong before: the rows were put in the key
sequence and the 0 was sorted ahead of key ordinal 1.

What is asserted here is the parser alone, on synthetic rows shaped exactly
like the catalogue projection the dialect renders (see
``TestIndexQuestion``). No server is needed: the live answer is the
integration suite's question, and the SQL Server CI job is where a real
``CREATE NONCLUSTERED INDEX ... INCLUDE (...) WHERE ...`` is read back.
"""

from rhosocial.activerecord.backend.expression.introspection import (
    IndexInfoQueryStatement,
)
from rhosocial.activerecord.backend.impl.sqlserver.backend import SQLServerBackend
from rhosocial.activerecord.backend.impl.sqlserver.config import SQLServerConnectionConfig
from rhosocial.activerecord.backend.impl.sqlserver.introspection import (
    SQLServerIntrospector,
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
    return SQLServerIntrospector(backend, executor=object())


def index_row(
    column_name,
    *,
    ordinal,
    included=0,
    descending=0,
    index="ix_orders",
    index_id_column=0,
    unique=0,
    primary=0,
    index_type="NONCLUSTERED",
    disabled=0,
    hypothetical=0,
    has_filter=0,
    filter_definition=None,
):
    """One catalogue row, in the projection the dialect renders."""
    return {
        "index_name": index,
        "is_unique": unique,
        "is_primary_key": primary,
        "index_type": index_type,
        "column_name": column_name,
        "column_position": ordinal,
        "is_descending_key": descending,
        "is_included_column": included,
        "index_column_id": index_id_column or ordinal,
        "is_disabled": disabled,
        "is_hypothetical": hypothetical,
        "has_filter": has_filter,
        "filter_definition": filter_definition,
    }


class TestIndexQuestion:
    """The question the parser's answer comes from."""

    def test_the_include_flag_is_projected(self):
        """Without this column, an INCLUDE row is indistinguishable from a key."""
        sql, _ = IndexInfoQueryStatement(
            make_introspector()._backend.dialect, table_name="orders"
        ).to_sql()
        assert "[ic].[is_included_column]" in sql

    def test_include_rows_are_tied_off_by_the_catalogue_column_id(self):
        """INCLUDE rows share ``key_ordinal`` 0, so the order needs a tie-break."""
        sql, _ = IndexInfoQueryStatement(
            make_introspector()._backend.dialect, table_name="orders"
        ).to_sql()
        assert "ORDER BY [i].[name], [ic].[key_ordinal], [ic].[index_column_id]" in sql


class TestParseIndexes:
    """The rows fold into core's ``IndexInfo``, key columns first."""

    def test_include_columns_keep_their_ordinal_and_are_marked(self):
        info = make_introspector().parse_indexes(
            [
                index_row("customer_id", ordinal=1, index_id_column=1),
                index_row("created_at", ordinal=2, index_id_column=2),
                index_row("status", ordinal=0, included=1, index_id_column=3),
                index_row("total", ordinal=0, included=1, index_id_column=4),
            ],
            "orders",
            "dbo",
        )[0]
        assert [column.name for column in info.columns] == [
            "customer_id",
            "created_at",
            "status",
            "total",
        ]
        assert [column.is_included for column in info.columns] == [
            False,
            False,
            True,
            True,
        ]
        assert [column.ordinal_position for column in info.columns] == [1, 2, 0, 0]

    def test_the_key_order_is_the_catalogue_ordinal_not_the_row_order(self):
        """A row order that puts an INCLUDE first must not reorder the keys."""
        info = make_introspector().parse_indexes(
            [
                index_row("status", ordinal=0, included=1, index_id_column=3),
                index_row("created_at", ordinal=2, descending=1, index_id_column=2),
                index_row("customer_id", ordinal=1, index_id_column=1),
            ],
            "orders",
            "dbo",
        )[0]
        assert [column.name for column in info.columns] == [
            "customer_id",
            "created_at",
            "status",
        ]

    def test_the_same_rows_answer_the_same_record_twice(self):
        rows = [
            index_row("status", ordinal=0, included=1, index_id_column=3),
            index_row("customer_id", ordinal=1, index_id_column=1),
            index_row("total", ordinal=0, included=1, index_id_column=4),
        ]
        introspector = make_introspector()
        first = introspector.parse_indexes(rows, "orders", "dbo")[0]
        second = introspector.parse_indexes(rows, "orders", "dbo")[0]
        assert first == second

    def test_the_direction_is_kept_per_column(self):
        info = make_introspector().parse_indexes(
            [
                index_row("customer_id", ordinal=1, descending=1, index_id_column=1),
                index_row("created_at", ordinal=2, index_id_column=2),
                index_row("status", ordinal=0, included=1, index_id_column=3),
            ],
            "orders",
            "dbo",
        )[0]
        assert [column.is_descending for column in info.columns] == [True, False, False]

    def test_a_row_without_the_flag_uses_the_ordinal(self):
        """An older projection (or a test double) still marks INCLUDE with 0."""
        rows = [
            index_row("customer_id", ordinal=1, index_id_column=1),
            index_row("status", ordinal=0, index_id_column=3),
        ]
        del rows[1]["is_included_column"]
        info = make_introspector().parse_indexes(rows, "orders", "dbo")[0]
        assert [(column.name, column.is_included) for column in info.columns] == [
            ("customer_id", False),
            ("status", True),
        ]

    def test_a_disabled_index_is_not_visible(self):
        info = make_introspector().parse_indexes(
            [index_row("customer_id", ordinal=1, disabled=1)],
            "orders",
            "dbo",
        )[0]
        assert info.is_visible is False
        # The raw flag stays where it always was, for ``list_index_states``.
        assert info.extra["is_disabled"] is True

    def test_a_hypothetical_index_is_not_visible(self):
        info = make_introspector().parse_indexes(
            [index_row("customer_id", ordinal=1, hypothetical=1)],
            "orders",
            "dbo",
        )[0]
        assert info.is_visible is False
        assert info.extra["is_hypothetical"] is True

    def test_a_usable_index_is_visible(self):
        info = make_introspector().parse_indexes(
            [index_row("customer_id", ordinal=1)],
            "orders",
            "dbo",
        )[0]
        assert info.is_visible is True

    def test_text_flags_are_read_as_bits(self):
        """A driver or double handing back ``"1"`` must not read as false."""
        info = make_introspector().parse_indexes(
            [index_row("customer_id", ordinal=1, disabled="0", hypothetical="1")],
            "orders",
            "dbo",
        )[0]
        assert info.is_visible is False
        assert info.extra["is_disabled"] is False
        assert info.extra["is_hypothetical"] is True

    def test_the_filter_definition_becomes_the_filter_condition(self):
        predicate = "([status] = 'paid')"
        info = make_introspector().parse_indexes(
            [
                index_row(
                    "status",
                    ordinal=1,
                    has_filter=1,
                    filter_definition=predicate,
                )
            ],
            "orders",
            "dbo",
        )[0]
        assert info.filter_condition == predicate
        assert info.extra["has_filter"] is True

    def test_an_unfiltered_index_carries_no_condition(self):
        info = make_introspector().parse_indexes([index_row("status", ordinal=1)], "orders", "dbo")[
            0
        ]
        assert info.filter_condition is None
        assert info.extra["has_filter"] is False

    def test_the_index_facts_are_read_from_the_first_row(self):
        info = make_introspector().parse_indexes(
            [
                index_row(
                    "customer_id",
                    ordinal=1,
                    unique=1,
                    primary=1,
                    index_type="CLUSTERED",
                )
            ],
            "orders",
            "dbo",
        )[0]
        assert (info.name, info.table_name, info.schema) == ("ix_orders", "orders", "dbo")
        assert info.is_unique is True
        assert info.is_primary is True
        assert info.extra["index_type"] == "CLUSTERED"

    def test_every_index_of_the_answer_gets_its_own_record(self):
        info = make_introspector().parse_indexes(
            [
                index_row("customer_id", ordinal=1, index="ix_a", index_id_column=1),
                index_row("status", ordinal=0, included=1, index="ix_a", index_id_column=2),
                index_row("created_at", ordinal=1, index="ix_b", index_id_column=1),
            ],
            "orders",
            "dbo",
        )
        assert [index.name for index in info] == ["ix_a", "ix_b"]
        assert [len(index.columns) for index in info] == [2, 1]
        assert [column.name for column in info[1].columns] == ["created_at"]
