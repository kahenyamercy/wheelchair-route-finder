"""
Metric spatial helpers.

Geometry is stored in SRID 4326 (degrees). PostGIS cannot run "within N metres" on
degree-based geometry, so these helpers cast to geography and work in true metres on the
Earth's surface.
"""

from django.contrib.gis.db.models import GeometryField
from django.db.models import BooleanField, F, FloatField, Func, Value
from django.db.models.functions import Cast

_GEOG = GeometryField(geography=True, srid=4326)


def _geog(expr):
    return Cast(expr, output_field=_GEOG)


def dwithin_m(field: str, geom, metres: float) -> Func:
    """Boolean expression: ``field`` lies within ``metres`` of ``geom``. Use in .filter()."""
    return Func(
        _geog(F(field)),
        _geog(Value(geom, output_field=GeometryField(srid=4326))),
        Value(float(metres), output_field=FloatField()),
        function="ST_DWithin",
        output_field=BooleanField(),
    )


def distance_m(field: str, geom) -> Func:
    """Geodesic distance in metres between ``field`` and ``geom``. Use in .annotate()."""
    return Func(
        _geog(F(field)),
        _geog(Value(geom, output_field=GeometryField(srid=4326))),
        function="ST_Distance",
        output_field=FloatField(),
    )
