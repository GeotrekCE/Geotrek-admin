from mapentity.layers import MapEntityVectorLayer

from geotrek.sensitivity.helpers import annotate_display_geom
from geotrek.sensitivity.models import SensitiveArea


class SensitivityVectorLayer(MapEntityVectorLayer):
    model = SensitiveArea
    id = f"{SensitiveArea.__name__.lower()}"  # id for data layer in vector tile
    # geom_display expands Point sensitive areas into species-radius circles, so
    # filter_geom_field is intentionally left unset to avoid clipping circles
    # whose center falls outside the requested tile envelope.
    geom_field = "geom_display"  # geom field to consider in qs
    tile_fields = ()

    def get_queryset(self, *args, **kwargs):
        return annotate_display_geom(
            SensitiveArea.objects.existing().select_related("species"),
            field_name="geom_display",
        )
