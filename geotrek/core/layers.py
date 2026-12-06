from mapentity.layers import MapEntityVectorLayer

from geotrek.core.models import Path


class PathVectorLayer(MapEntityVectorLayer):
    model = Path
    id = "path"  # id for data layer in vector tile
    tile_fields = ("name",)
    max_zoom = 15  # ~0.3m grid precision at tile_extent=4096; MapLibre overzooms z16..22

    def get_queryset(self, *args, **kwargs):
        """Hide all ``Path`` records that are not marked as visible."""
        return Path.objects.filter(visible=True)
