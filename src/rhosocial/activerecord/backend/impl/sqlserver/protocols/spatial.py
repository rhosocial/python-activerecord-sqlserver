# src/rhosocial/activerecord/backend/impl/sqlserver/protocols/spatial.py
"""SQL Server spatial data type protocol.

SQL Server exposes spatial operations through the ``geometry``/``geography``
types (``geometry::STGeomFromText``, ``geom.STAsText()``, ...). Each
formatter accepts its expression node and reads the state off
``expr.<attr>``.
"""

from typing import TYPE_CHECKING, Protocol, Tuple, runtime_checkable

if TYPE_CHECKING:  # pragma: no cover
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


@runtime_checkable
class SQLServerSpatialSupport(Protocol):
    """SQL Server spatial data type protocol."""

    def is_spatial_type_available(self, type_name: str) -> bool:
        """Whether the named spatial data type exists (2008+).

        This is a name lookup, not a capability switch: the answer depends on
        which type name is asked about.
        """
        ...

    def supports_spatial_index(self) -> bool:
        """Whether SPATIAL indexes are supported (2008+)."""
        ...

    def supports_geojson(self) -> bool:
        """Whether STAsGeoJSON is available in the installed types assembly."""
        ...

    def format_spatial_literal_expression(self, expr: "SQLServerSpatialLiteralExpression") -> Tuple[str, tuple]:
        """Format a :class:`SQLServerSpatialLiteralExpression` node."""
        ...

    def format_st_geom_from_text_expression(self, expr: "SQLServerSTGeomFromTextExpression") -> Tuple[str, tuple]:
        """Format a :class:`SQLServerSTGeomFromTextExpression` node."""
        ...

    def format_st_as_text_expression(self, expr: "SQLServerSTAsTextExpression") -> Tuple[str, tuple]:
        """Format a :class:`SQLServerSTAsTextExpression` node."""
        ...

    def format_st_as_geo_json_expression(self, expr: "SQLServerSTAsGeoJSONExpression") -> Tuple[str, tuple]:
        """Format a :class:`SQLServerSTAsGeoJSONExpression` node."""
        ...

    def format_st_distance_expression(self, expr: "SQLServerSTDistanceExpression") -> Tuple[str, tuple]:
        """Format a :class:`SQLServerSTDistanceExpression` node."""
        ...

    def format_st_within_expression(self, expr: "SQLServerSTWithinExpression") -> Tuple[str, tuple]:
        """Format a :class:`SQLServerSTWithinExpression` node."""
        ...

    def format_st_contains_expression(self, expr: "SQLServerSTContainsExpression") -> Tuple[str, tuple]:
        """Format a :class:`SQLServerSTContainsExpression` node."""
        ...

    def format_st_distance_sphere_expression(self, expr: "SQLServerSTDistanceSphereExpression") -> Tuple[str, tuple]:
        """Format a :class:`SQLServerSTDistanceSphereExpression` node."""
        ...

    def format_st_intersects_expression(self, expr: "SQLServerSTIntersectsExpression") -> Tuple[str, tuple]:
        """Format a :class:`SQLServerSTIntersectsExpression` node."""
        ...

    def format_create_spatial_index_statement(self, expr: "SQLServerCreateSpatialIndexStatement") -> Tuple[str, tuple]:
        """Format a :class:`SQLServerCreateSpatialIndexStatement` node."""
        ...
