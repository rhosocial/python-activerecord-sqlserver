# src/rhosocial/activerecord/backend/impl/sqlserver/expression/objects/objects.py
"""The schema-object kinds SQL Server adds to the shared tree.

Every named object the backend touches is a
:class:`~rhosocial.activerecord.backend.expression.objects.SchemaObject`: three
fixed slots (catalog, schema, name), no formatting, no dialect. The shared tree
in ``backend.expression.objects`` already names the kinds SQL Server uses for
tables, views, indexes, sequences, types and routines. Two things are missing,
and they are defined here rather than smuggled into name strings:

:class:`SQLServerTable`
    SQL Server has no ``TEMPORARY`` keyword. A temporary table is spelled by
    prefixing the *name* with ``#``, so the prefix is part of what the table is
    called rather than a formatting decision. ``temporary`` is therefore a field
    on the object, settled once at construction, and the qualified-name formatter
    never has to ask whether it is looking at a temporary table.
:class:`SQLServerPartitionFunction` / :class:`SQLServerPartitionScheme`
    SQL Server's partitioning model has two named objects of its own. The
    shared tree does not name them yet; deriving them straight from
    :class:`SchemaObject` keeps them in the same tree with the same three slots
    and leaves promotion to a shared subclass for when another engine grows the
    same pair.

Because these three kinds are SQL Server's own, they declare the formatter that
formats them and the dialect implements it: ``format_table_object`` is already
core's for every table, so :class:`SQLServerTable` inherits it, while the two
partition kinds each get a small formatter on
:class:`~...mixins.partition.SQLServerPartitionMixin`.
"""

from typing import Optional

from rhosocial.activerecord.backend.expression.objects import SchemaObject, Table

__all__ = [
    "SQLServerTable",
    "LocalTemporaryName",
    "SQLServerPartitionFunction",
    "SQLServerPartitionScheme",
    "PartitionFunction",
    "PartitionScheme",
]


class LocalTemporaryName(str):
    """A table name explicitly declared to carry SQL Server's local ``#``.

    This is a :class:`str` subclass, so it drops into every place a name is
    used -- formatting, identity and comparison -- without changing the shape
    of :attr:`SQLServerTable.name`. What it adds is a *declaration*: passing
    one of these says "this name already is a local temporary name" without
    the constructor having to inspect a string boundary to guess. The
    constructor asks ``isinstance(name, LocalTemporaryName)`` and therefore
    never mistakes a spelled prefix for a declared kind.

    Callers holding a name that already begins with ``#`` wrap it in this type
    to keep that fact explicit; callers with an ordinary name pass a plain
    ``str`` together with ``temporary=True`` and let the constructor fold the
    marker in once.
    """

    __slots__ = ()

    def __new__(cls, name: str) -> "LocalTemporaryName":
        return super().__new__(cls, name)


class SQLServerTable(Table):
    """A SQL Server table, whose ``#``-prefixed temporary form is a field.

    ``temporary`` records what the table *is*, and the ``#`` prefix is folded
    into :attr:`name` at construction. That is what keeps the qualified-name
    formatter free of a ``if temporary:`` branch: ``CREATE TABLE [#stage]`` and
    ``CREATE TABLE [stage]`` differ only in the object, not in how the object
    is formatted.
    """
    KIND_RESERVED = ("SQLServer",)

    __slots__ = ("temporary",)

    def __init__(
        self,
        dialect,
        name: str,
        *,
        temporary: bool = False,
        catalog_name: Optional[str] = None,
        schema_name: Optional[str] = None,
        catalog_need_quote: bool = True,
        schema_need_quote: bool = True,
        name_need_quote: bool = True,
    ) -> None:
        """Record the table's identity.

        Args:
            dialect: The dialect that will format this table.
            name: The table's own name, without the temporary marker. When the
                caller already has a local temporary name, pass it wrapped in
                :class:`LocalTemporaryName`; that declares the marker instead
                of asking the constructor to probe a string boundary.
            temporary: Whether this is a ``#``-prefixed temporary table.
            catalog_name: Outermost namespace, or ``None`` when the table
                lives in the default catalog.
            schema_name: The schema the table lives in, or ``None``.
            catalog_need_quote: Whether the catalog name needs brackets.
            schema_need_quote: Whether the schema name needs brackets.
            name_need_quote: Whether the table name needs brackets.

        The identity parameters are named rather than collected into a
        catch-all: ``get_params()`` reads every constructor parameter under
        its own name, and an artifact cannot carry names a ``**kwargs``
        accepted without ever declaring (the core forbids the catch-all on
        expression classes for exactly this reason).
        """
        super().__init__(
            dialect,
            name,
            catalog_name=catalog_name,
            schema_name=schema_name,
            catalog_need_quote=catalog_need_quote,
            schema_need_quote=schema_need_quote,
            name_need_quote=name_need_quote,
        )
        self.temporary = bool(temporary)
        # The local-temporary marker is a declared shape, not a spelling to be
        # probed: an already-marked name is one wrapped in LocalTemporaryName.
        if self.temporary and not isinstance(name, LocalTemporaryName):
            self.name = LocalTemporaryName(f"#{name}")

    def identity(self) -> tuple:
        """The comparable payload, widened with :attr:`temporary`.

        ``SQLServerTable("t", temporary=True)`` and ``SQLServerTable("#t")``
        name the same table in SQL Server but disagree about what the object
        is, so both the flag and the resulting name take part.
        """
        return super().identity() + (self.temporary,)


class SQLServerPartitionFunction(SchemaObject):
    """A SQL Server ``PARTITION FUNCTION``.

    Named by ``CREATE PARTITION FUNCTION`` and referenced by name from a
    partition scheme, so it formats through the dialect's
    ``format_partition_function_object``.
    """

    KIND_RESERVED = ("SQLServer",)

    @property
    def format_method(self) -> str:
        """The dialect formatting method that formats this partition function."""
        return "format_partition_function_object"


class SQLServerPartitionScheme(SchemaObject):
    """A SQL Server ``PARTITION SCHEME``.

    Named by ``CREATE PARTITION SCHEME`` and referenced from ``CREATE TABLE ...
    ON <scheme>``, so it formats through the dialect's
    ``format_partition_scheme_object``.
    """

    KIND_RESERVED = ("SQLServer",)

    @property
    def format_method(self) -> str:
        """The dialect formatting method that formats this partition scheme."""
        return "format_partition_scheme_object"


#: Public names kept for callers written before the classes took the backend's
#: own prefix; both aliases name the same class object, with no second kind.
PartitionFunction = SQLServerPartitionFunction
PartitionScheme = SQLServerPartitionScheme