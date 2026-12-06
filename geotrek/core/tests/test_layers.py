import mercantile
from django.test import TestCase
from mapentity.layers import MapEntityVectorLayer

from geotrek.core.layers import PathVectorLayer
from geotrek.core.tests.factories import PathFactory


class PathVectorLayerTest(TestCase):
    def test_get_queryset(self):
        path_named = PathFactory.create(name="Sentier des crêtes", visible=True)
        path_unnamed = PathFactory.create(name="", visible=True)
        path_invisible = PathFactory.create(name="Secret", visible=False)

        layer = PathVectorLayer()
        qs = layer.get_queryset()

        self.assertIn(path_named, qs)
        self.assertIn(path_unnamed, qs)
        self.assertNotIn(path_invisible, qs)

        for obj in qs:
            if obj.pk == path_named.pk:
                self.assertEqual(obj.name, "Sentier des crêtes")
            elif obj.pk == path_unnamed.pk:
                self.assertEqual(obj.name, "")

    def test_vectortiles_v2_config_and_generation(self):
        path = PathFactory.create(name="GR 54", visible=True)
        centroid = path.geom.centroid.transform(4326, clone=True)

        layer = PathVectorLayer()
        self.assertIsInstance(layer, MapEntityVectorLayer)
        self.assertEqual(layer.get_id_field(), "id")
        self.assertEqual(layer.get_max_zoom(), 15)
        self.assertEqual(layer.get_tile_fields(), ("name",))
        self.assertEqual(
            layer.get_tilejson_vector_layer()["fields"], {"name": "String"}
        )
        self.assertIsNotNone(layer.get_simplify_tolerance(10))
        self.assertIsNone(layer.get_simplify_tolerance(12))

        for zoom in (10, 12):
            tile_coords = mercantile.tile(centroid.x, centroid.y, zoom)
            tile = layer.get_tile(tile_coords.x, tile_coords.y, tile_coords.z)
            self.assertIsInstance(tile, bytes)
            self.assertGreater(len(tile), 0)
