from django.utils.translation import gettext as _
from mapentity.layers import MapEntityVectorLayer

from geotrek.core.models import Path


class PathVectorLayer(MapEntityVectorLayer):
    model = Path
    id = "path"  # id for data layer in vector tile
    tile_fields = ("name",)

    def get_queryset(self, *args, **kwargs):
        """Hide all ``Path`` records that are not marked as visible."""
        qs = Path.objects.filter(visible=True)
        qs = qs.extra(
            select={
                "name": "CASE WHEN name IS NULL OR name = '' THEN CONCAT(%s || ' ' || id) ELSE name END"
            },
            select_params=(_("path"),),
        )
        return qs
