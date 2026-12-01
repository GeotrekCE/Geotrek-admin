import json
import os
from io import StringIO

from django.contrib.gis.geos import GEOSGeometry, LineString
from django.core.management import call_command
from django.test import TestCase

from geotrek import settings
from geotrek.common.tests.test_parsers import JSONParser
from geotrek.core.mixins.parsers import PointTopologyParserMixin
from geotrek.core.models import Path, PathAggregation
from geotrek.core.tests.factories import PathFactory
from geotrek.core.tests.models import PointTopologyTestModel


class PointTopologyTestModelParser(PointTopologyParserMixin, JSONParser):
    model = PointTopologyTestModel
    fields = {"name": "name", "geom": "geometry"}

    def build_geos_geometry(self, src, val):
        return GEOSGeometry(json.dumps(val))


class PointTopologyTestModelParserMissingMethod(PointTopologyParserMixin, JSONParser):
    model = PointTopologyTestModel
    fields = {"name": "name", "geom": "geometry"}


class PointTopologyParserMixinTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.path = PathFactory.create(
            geom=LineString((2.0, 45.0), (5.0, 47.0), srid=4326)
        )

    def get_test_data_file_path(self, filename):
        return os.path.join(os.path.dirname(__file__), "data", filename)

    def test_instantiation_fails_without_build_geos_geometry_definition(self):
        with self.assertRaises(TypeError):
            PointTopologyTestModelParserMissingMethod()

    def test_object_parsing_fails_when_geom_is_incorrect(self):
        output = StringIO()
        filename = self.get_test_data_file_path(
            "point_topology_test_model_wrong_geom.json"
        )
        call_command(
            "import",
            "geotrek.core.tests.test_mixins.PointTopologyTestModelParser",
            filename,
            verbosity=2,
            stdout=output,
        )
        self.assertIn(
            "Invalid geometry type: should be 'Point', not 'LineString'",
            output.getvalue(),
        )
        self.assertIn("Cannot import object: geometry is None", output.getvalue())
        self.assertIn(
            "Could not parse geometry from value '{'type': 'Point'}'",
            output.getvalue(),
        )

        # Check that the last object, which is correct, has been parsed despite the previous errors:
        self.assertEqual(len(PointTopologyTestModel.objects.all()), 1)
        PointTopologyTestModel.objects.get(name="Correct object")

    def test_object_parsing_succeeds_when_a_path_exists(self):
        filename = self.get_test_data_file_path(
            "point_topology_test_model_objects.json"
        )
        call_command(
            "import",
            "geotrek.core.tests.test_mixins.PointTopologyTestModelParser",
            filename,
            verbosity=0,
        )
        test_objects = PointTopologyTestModel.objects.all()
        self.assertEqual(len(test_objects), 2)
        obj_1 = test_objects.get(name="test1")
        obj_2 = test_objects.get(name="test2")

        obj_1_path = obj_1.topo_object.paths.get()
        self.assertEqual(obj_1_path, self.path)
        self.assertEqual(len(PathAggregation.objects.filter(topo_object=obj_1)), 1)
        self.assertEqual(obj_1.topo_object.kind, "POINTTOPOLOGYTESTMODEL")
        self.assertAlmostEqual(obj_1.topo_object.offset, -55184.442, places=2)
        self.assertEqual(obj_1.geom.geom_type, "Point")
        self.assertEqual(obj_1.geom.srid, settings.SRID)
        self.assertAlmostEqual(obj_1.geom.x, 700000.000, places=2)
        self.assertAlmostEqual(obj_1.geom.y, 6433418.985, places=2)

        obj_2_path = obj_2.topo_object.paths.get()
        self.assertEqual(obj_2_path, self.path)
        self.assertEqual(len(PathAggregation.objects.filter(topo_object=obj_2)), 1)
        self.assertEqual(obj_2.topo_object.kind, "POINTTOPOLOGYTESTMODEL")
        self.assertAlmostEqual(obj_2.topo_object.offset, -28914.952, places=2)
        self.assertEqual(obj_2.geom.geom_type, "Point")
        self.assertEqual(obj_2.geom.srid, settings.SRID)
        self.assertAlmostEqual(obj_2.geom.x, 777390.880, places=2)
        self.assertAlmostEqual(obj_2.geom.y, 6544963.910, places=2)

    def test_object_parsing_succeeds_when_there_is_no_path(self):
        Path.objects.all().delete()
        filename = self.get_test_data_file_path(
            "point_topology_test_model_objects.json"
        )
        call_command(
            "import",
            "geotrek.core.tests.test_mixins.PointTopologyTestModelParser",
            filename,
            verbosity=0,
        )
        test_objects = PointTopologyTestModel.objects.all()
        self.assertEqual(len(test_objects), 2)
        obj_1 = test_objects.get(name="test1")
        obj_2 = test_objects.get(name="test2")

        self.assertEqual(obj_1.topo_object.kind, "POINTTOPOLOGYTESTMODEL")
        self.assertEqual(obj_1.topo_object.offset, 0)
        self.assertEqual(obj_1.geom.geom_type, "Point")
        self.assertEqual(obj_1.geom.srid, settings.SRID)
        self.assertAlmostEqual(obj_1.geom.x, 700000.000, places=2)
        self.assertAlmostEqual(obj_1.geom.y, 6433418.985, places=2)

        self.assertEqual(obj_2.topo_object.kind, "POINTTOPOLOGYTESTMODEL")
        self.assertEqual(obj_2.topo_object.offset, 0)
        self.assertEqual(obj_2.geom.geom_type, "Point")
        self.assertEqual(obj_2.geom.srid, settings.SRID)
        self.assertAlmostEqual(obj_2.geom.x, 777390.880, places=2)
        self.assertAlmostEqual(obj_2.geom.y, 6544963.910, places=2)

    def test_object_without_geom_does_not_reuse_previous_object_geom(self):
        filename = self.get_test_data_file_path(
            "point_topology_test_model_missing_geom.json"
        )
        call_command(
            "import",
            "geotrek.core.tests.test_mixins.PointTopologyTestModelParser",
            filename,
            verbosity=0,
        )
        test_objects = PointTopologyTestModel.objects.all()
        self.assertEqual(len(test_objects), 2)
        obj_1 = test_objects.get(name="test1")
        obj_2 = test_objects.get(name="test2")

        if settings.TREKKING_TOPOLOGY_ENABLED:
            obj_1_path = obj_1.topo_object.paths.get()
            self.assertEqual(obj_1_path, self.path)
        self.assertAlmostEqual(obj_1.geom.x, 700000.000, places=2)
        self.assertAlmostEqual(obj_1.geom.y, 6433418.985, places=2)

        # The second object has no geometry in the file
        if settings.TREKKING_TOPOLOGY_ENABLED:
            self.assertFalse(obj_2.topo_object.paths.exists())
        self.assertNotEqual(obj_2.geom, obj_1.geom)
