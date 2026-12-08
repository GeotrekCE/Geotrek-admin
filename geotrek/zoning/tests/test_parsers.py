import datetime
import json
import os
from io import StringIO
from unittest import mock

from django.conf import settings
from django.contrib.gis.geos import MultiPolygon, Point, Polygon, WKTWriter
from django.core.management import call_command
from django.test import TestCase, override_settings

from geotrek.common.models import FileType
from geotrek.common.parsers import RowImportError
from geotrek.common.tests.factories import RecordSourceFactory, TargetPortalFactory
from geotrek.common.tests.mixins import GeotrekParserTestMixin
from geotrek.zoning.models import (
    City,
    District,
    RestrictedArea,
    RestrictedAreaType,
    VigilanceArea,
    VigilanceAreaType,
    VigilanceLevel,
)
from geotrek.zoning.parsers import (
    CityParser,
    GeotrekVigilanceAreaParser,
    OpenStreetMapCityParser,
    OpenStreetMapDistrictParser,
    OpenStreetMapRestrictedAreaParser,
    VigilanceAreaGeoFileParser,
)

WKT = (
    b"MULTIPOLYGON (((309716.2814 6698350.2022, 330923.9024 6728938.1171, "
    b"341391.7666 6698214.2559, 309716.2814 6698350.2022)))"
)


class CityParserTest(TestCase):
    def test_good_data(self):
        filename = os.path.join(os.path.dirname(__file__), "data", "city.shp")
        call_command(
            "import", "geotrek.zoning.parsers.CityParser", filename, verbosity=0
        )
        city = City.objects.get()
        self.assertEqual(city.code, "99999")
        self.assertEqual(city.name, "Trifouilli-les-Oies")
        self.assertEqual(WKTWriter(precision=4).write(city.geom), WKT)

    def test_wrong_geom(self):
        filename = os.path.join(os.path.dirname(__file__), "data", "line.geojson")
        output = StringIO()
        call_command(
            "import",
            "geotrek.zoning.parsers.CityParser",
            filename,
            verbosity=2,
            stdout=output,
        )
        self.assertEqual(City.objects.count(), 0)
        self.assertIn(
            "Invalid geometry type for field 'GEOM'. Should be (Multi)Polygon, not LineString",
            output.getvalue(),
        )


class FilterGeomTest(TestCase):
    def setUp(self):
        self.parser = CityParser()

    def test_empty_geom(self):
        self.assertEqual(self.parser.filter_geom("geom", None), None)
        self.assertFalse(self.parser.warnings)

    def test_invalid_geom(self):
        geom = MultiPolygon(Polygon(((0, 0), (0, 1), (1, 0), (1, 1), (0, 0))))
        self.assertEqual(self.parser.filter_geom("geom", geom), None)
        self.assertTrue(self.parser.warnings)

    def test_polygon(self):
        geom = Polygon(((0, 0), (0, 1), (1, 1), (1, 0), (0, 0)))
        self.assertEqual(self.parser.filter_geom("geom", geom), MultiPolygon(geom))
        self.assertFalse(self.parser.warnings)

    def test_multipolygon(self):
        geom = MultiPolygon(Polygon(((0, 0), (0, 1), (1, 1), (1, 0), (0, 0))))
        self.assertEqual(self.parser.filter_geom("geom", geom), geom)
        self.assertFalse(self.parser.warnings)


class TestGeotrekVigilanceAreaParser(GeotrekVigilanceAreaParser):
    url = "https://test.fr"
    create_categories = True

    field_options = {
        "geom": {"required": True},
    }


class VigilanceAreaGeotrekParserTests(GeotrekParserTestMixin, TestCase):
    app_label = "zoning"

    @classmethod
    def setUpTestData(cls):
        cls.filetype = FileType.objects.create(type="Photographie")

    @mock.patch("requests.get")
    @mock.patch("requests.head")
    @override_settings(MODELTRANSLATION_DEFAULT_LANGUAGE="en")
    def test_create(self, mocked_head, mocked_get):
        self.mock_time = 0
        self.mock_json_order = [
            ("zoning", "structure.json"),
            ("zoning", "sources.json"),
            ("zoning", "vigilance_levels.json"),
            ("zoning", "vigilance_area_types.json"),
            ("zoning", "vigilance_area_ids.json"),
            ("zoning", "vigilance_area.json"),
        ]

        # Mock GET
        mocked_get.return_value.status_code = 200
        mocked_get.return_value.json = self.mock_json
        mocked_get.return_value.content = b""
        mocked_head.return_value.status_code = 200

        call_command(
            "import",
            "geotrek.zoning.tests.test_parsers.TestGeotrekVigilanceAreaParser",
            verbosity=0,
        )
        self.assertEqual(VigilanceArea.objects.count(), 2)
        vigilance_area = VigilanceArea.objects.all().first()
        self.assertEqual(vigilance_area.name, "area 1")
        self.assertEqual(vigilance_area.name_fr, "zone 1")
        self.assertEqual(vigilance_area.name_en, "area 1")
        self.assertEqual(vigilance_area.name_es, "area 1")
        self.assertEqual(vigilance_area.description, "<p>description 1</p>")
        self.assertEqual(vigilance_area.description_fr, "<p>description 1</p>")
        self.assertEqual(vigilance_area.description_en, "<p>description 1</p>")
        self.assertEqual(vigilance_area.description_es, "<p>description 1</p>")
        self.assertEqual(
            vigilance_area.practical_info, "<p>practical information 1</p>"
        )
        self.assertEqual(vigilance_area.practical_info_fr, "<p>info pratique 1</p>")
        self.assertEqual(
            vigilance_area.practical_info_en, "<p>practical information 1</p>"
        )
        self.assertEqual(
            vigilance_area.practical_info_es, "<p>practical information 1</p>"
        )
        self.assertEqual(vigilance_area.published, True)
        self.assertEqual(str(vigilance_area.structure), "Structure 1")
        self.assertEqual(str(vigilance_area.vigilance_area_type), "Pastoralism")
        self.assertEqual(str(vigilance_area.vigilance_level), "Advise")
        self.assertEqual(vigilance_area.impracticable, True)
        self.assertEqual(str(vigilance_area.sources.first()), "source 1")
        self.assertEqual(vigilance_area.external_info_url, "https://test.fr")
        self.assertEqual(vigilance_area.eid, "43ce926d-9236-4a62-ac7f-799d1c024b5a")

        self.assertEqual(vigilance_area.geom.geom_type, "MultiPolygon")
        self.assertEqual(vigilance_area.geom.srid, settings.SRID)
        self.assertAlmostEqual(
            vigilance_area.geom.coords[0][0][0][0], 568961.22561, places=5
        )
        self.assertAlmostEqual(
            vigilance_area.geom.coords[0][0][0][1], 6285641.887099, places=5
        )
        self.assertAlmostEqual(
            vigilance_area.geom.coords[0][0][1][0], 565156.525202, places=5
        )
        self.assertAlmostEqual(
            vigilance_area.geom.coords[0][0][1][1], 6281302.045899, places=5
        )
        self.assertAlmostEqual(
            vigilance_area.geom.coords[0][0][2][0], 570938.033360, places=5
        )
        self.assertAlmostEqual(
            vigilance_area.geom.coords[0][0][2][1], 6275156.357207, places=5
        )
        self.assertAlmostEqual(
            vigilance_area.geom.coords[0][0][3][0], 568961.22561, places=5
        )
        self.assertAlmostEqual(
            vigilance_area.geom.coords[0][0][3][1], 6285641.887099, places=5
        )

        vigilance_levels = list(
            VigilanceLevel.objects.all().values_list("name_en", flat=True)
        )
        self.assertEqual(vigilance_levels, ["Advise", "Warning"])
        vigilance_types = list(
            VigilanceAreaType.objects.all().values_list("name_en", flat=True)
        )
        self.assertEqual(vigilance_types, ["Pastoralism", "Natural risk"])

        periods = list(vigilance_area.periods.all())
        self.assertEqual(periods[0].start_date, datetime.date(2026, 8, 4))
        self.assertEqual(periods[0].end_date, datetime.date(2026, 8, 28))
        self.assertEqual(periods[0].active_days, [0, 1, 2])
        self.assertEqual(periods[0].annual, True)
        self.assertEqual(periods[1].start_date, datetime.date(2026, 8, 4))
        self.assertEqual(periods[1].end_date, None)
        self.assertEqual(periods[1].active_days, [])
        self.assertEqual(periods[1].annual, False)


class VigilanceAreaParserTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        VigilanceAreaType.objects.create(name="Ecobuage")
        VigilanceLevel.objects.create(name="Alerte")
        TargetPortalFactory.create(name="portail 1")
        RecordSourceFactory.create(name="source 2")

    def test_good_data(self):
        filename = os.path.join(
            os.path.dirname(__file__), "data", "vigilance_area.geojson"
        )
        call_command(
            "import",
            "geotrek.zoning.parsers.VigilanceAreaGeoFileParser",
            filename,
            verbosity=0,
        )
        vigilance_area = VigilanceArea.objects.get(eid="1")
        self.assertEqual(vigilance_area.name, "area 2")
        self.assertEqual(vigilance_area.description, "description")
        self.assertEqual(vigilance_area.practical_info, "ceci est une info pratique")
        self.assertEqual(vigilance_area.published, True)
        self.assertEqual(str(vigilance_area.vigilance_area_type), "Ecobuage")
        self.assertEqual(str(vigilance_area.vigilance_level), "Alerte")
        self.assertEqual(vigilance_area.impracticable, True)
        self.assertEqual(str(vigilance_area.portals.first()), "portail 1")
        self.assertEqual(str(vigilance_area.sources.first()), "source 2")
        self.assertEqual(str(vigilance_area.vigilance_level), "Alerte")
        self.assertEqual(str(vigilance_area.vigilance_area_type), "Ecobuage")
        self.assertEqual(vigilance_area.external_info_url, "https://url.com")

        self.assertEqual(vigilance_area.geom.geom_type, "MultiPolygon")
        self.assertEqual(vigilance_area.geom.srid, settings.SRID)

        self.assertEqual(vigilance_area.periods.count(), 1)

        period = vigilance_area.periods.first()
        self.assertEqual(period.start_date, datetime.date(2026, 11, 3))
        self.assertEqual(period.end_date, datetime.date(2026, 11, 25))
        self.assertEqual(period.active_days, [0, 1, 2, 3, 4])
        self.assertEqual(period.annual, True)

        vigilance_area = VigilanceArea.objects.get(eid="2")
        self.assertEqual(vigilance_area.geom.geom_type, "MultiPolygon")

    def test_geom_null(self):
        parser = VigilanceAreaGeoFileParser()
        with self.assertRaises(RowImportError):
            parser.filter_geom("geom", None)

    def test_wrong_geom(self):
        parser = VigilanceAreaGeoFileParser()
        with self.assertRaises(RowImportError):
            point = Point(0, 0, settings.SRID)
            parser.filter_geom("geom", point)

    def test_wrong_period_definition(self):
        filename = os.path.join(
            os.path.dirname(__file__), "data", "vigilance_area_wrong_period.geojson"
        )
        call_command(
            "import",
            "geotrek.zoning.parsers.VigilanceAreaGeoFileParser",
            filename,
            verbosity=0,
        )
        # only start is define
        vigilance_area = VigilanceArea.objects.get(eid="3")
        period = vigilance_area.periods.first()
        self.assertEqual(period.start_date, datetime.date(2026, 11, 3))
        self.assertEqual(period.end_date, None)
        self.assertEqual(period.active_days, [])
        self.assertEqual(period.annual, False)

        # nothing is defined
        vigilance_area = VigilanceArea.objects.get(eid="4")
        period = vigilance_area.periods.count()
        self.assertEqual(vigilance_area.periods.count(), 0)


class TestDistrictOpenStreetMapParser(OpenStreetMapDistrictParser):
    provider = "OpenStreetMap"
    tags = [[{"boundary": "administrative"}, {"admin_level": "6"}]]


class OpenStreetMapDistrictParserTests(TestCase):
    @mock.patch("geotrek.common.parsers.requests.get")
    def import_district(self, nominatim_file, mocked):
        def mocked_json_overpass():
            filename = os.path.join(
                os.path.dirname(__file__), "data", "district_OSM.json"
            )
            with open(filename) as f:
                return json.load(f)

        def mocked_json_nominatim():
            filename = os.path.join(os.path.dirname(__file__), "data", nominatim_file)
            with open(filename) as f:
                return json.load(f)

        response1 = mock.Mock()
        response1.json = mocked_json_overpass
        response1.status_code = 200

        response2 = mock.Mock()
        response2.json = mocked_json_nominatim
        response2.status_code = 200

        mocked.side_effect = [response1, response2]

        call_command(
            "import",
            "geotrek.zoning.tests.test_parsers.TestDistrictOpenStreetMapParser",
        )

        self.districts = District.objects.order_by("pk").all()

    def test_query_OSM(self):
        query = TestDistrictOpenStreetMapParser().build_query()

        self.assertIn(
            "(relation['boundary'='administrative']['admin_level'='6'];);out tags;",
            query,
        )

    def test_multipolygon_OSM(self):
        nominatim_file = os.path.join(
            os.path.dirname(__file__), "data", "OSM_multipolygon.json"
        )
        self.import_district(nominatim_file)

        self.assertEqual(len(self.districts), 1)
        self.assertEqual(type(self.districts[0].geom), MultiPolygon)
        self.assertEqual(len(self.districts[0].geom), 2)

        # test the first point of each polygon
        self.assertAlmostEqual(
            self.districts[0].geom.coords[0][0][0][0], 869953.433, places=2
        )
        self.assertAlmostEqual(
            self.districts[0].geom.coords[0][0][0][1], 6365109.915, places=2
        )

        self.assertAlmostEqual(
            self.districts[0].geom.coords[1][0][0][0], 872596.909, places=2
        )
        self.assertAlmostEqual(
            self.districts[0].geom.coords[1][0][0][1], 6367024.025, places=2
        )

    def test_polygon_OSM(self):
        nominatim_file = os.path.join(
            os.path.dirname(__file__), "data", "OSM_polygon.json"
        )
        self.import_district(nominatim_file)

        self.assertEqual(len(self.districts), 1)
        self.assertEqual(type(self.districts[0].geom), MultiPolygon)
        self.assertEqual(len(self.districts[0].geom), 1)

        # test the first point of each polygon
        self.assertAlmostEqual(
            self.districts[0].geom.coords[0][0][0][0], 872596.909, places=2
        )
        self.assertAlmostEqual(
            self.districts[0].geom.coords[0][0][0][1], 6367024.025, places=2
        )

    def test_name_OSM(self):
        nominatim_file = os.path.join(
            os.path.dirname(__file__), "data", "OSM_polygon.json"
        )
        self.import_district(nominatim_file)

        self.assertEqual(self.districts[0].name, "Venterol")


class TestRestrictedAreaOpenStreetMapParser(OpenStreetMapRestrictedAreaParser):
    provider = "OpenStreetMap"
    tags = [{"protected_area": "2"}]
    area_type = "Inconnu"


class OpenStreetMapRestrictedAreaParserTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.area_type = RestrictedAreaType.objects.create(name="Inconnu")

    @mock.patch("geotrek.common.parsers.requests.get")
    def import_restrictedarea(self, nominatim_file, status_code, mocked):
        def mocked_json_overpass():
            filename = os.path.join(
                os.path.dirname(__file__), "data", "restrictedarea_OSM.json"
            )
            with open(filename) as f:
                return json.load(f)

        def mocked_json_nominatim():
            filename = os.path.join(os.path.dirname(__file__), "data", nominatim_file)
            with open(filename) as f:
                return json.load(f)

        response1 = mock.Mock()
        response1.json = mocked_json_overpass
        response1.status_code = 200

        response2 = mock.Mock()
        response2.json = mocked_json_nominatim
        response2.status_code = status_code

        mocked.side_effect = [response1, response2]

        output = StringIO()
        call_command(
            "import",
            "geotrek.zoning.tests.test_parsers.TestRestrictedAreaOpenStreetMapParser",
            verbosity=2,
            stdout=output,
        )

        self.output = output.getvalue()
        self.restricted_areas = RestrictedArea.objects.order_by("pk").all()

    def test_multipolygon_OSM(self):
        nominatim_file = os.path.join(
            os.path.dirname(__file__), "data", "OSM_multipolygon.json"
        )
        self.import_restrictedarea(nominatim_file, 200)

        self.assertEqual(self.restricted_areas.count(), 1)
        self.assertEqual(type(self.restricted_areas[0].geom), MultiPolygon)
        self.assertEqual(len(self.restricted_areas[0].geom), 2)

        # test the first point of each polygon
        self.assertAlmostEqual(
            self.restricted_areas[0].geom.coords[0][0][0][0], 869953.433, places=2
        )
        self.assertAlmostEqual(
            self.restricted_areas[0].geom.coords[0][0][0][1], 6365109.915, places=2
        )

        self.assertAlmostEqual(
            self.restricted_areas[0].geom.coords[1][0][0][0], 872596.909, places=2
        )
        self.assertAlmostEqual(
            self.restricted_areas[0].geom.coords[1][0][0][1], 6367024.025, places=2
        )

    def test_polygon_OSM(self):
        nominatim_file = os.path.join(
            os.path.dirname(__file__), "data", "OSM_polygon.json"
        )
        self.import_restrictedarea(nominatim_file, 200)

        self.assertEqual(self.restricted_areas.count(), 1)
        self.assertEqual(type(self.restricted_areas[0].geom), MultiPolygon)
        self.assertEqual(len(self.restricted_areas[0].geom), 1)

        # test the first point of each polygon
        self.assertAlmostEqual(
            self.restricted_areas[0].geom.coords[0][0][0][0], 872596.909, places=2
        )
        self.assertAlmostEqual(
            self.restricted_areas[0].geom.coords[0][0][0][1], 6367024.025, places=2
        )

    def test_geom_does_not_exist(self):
        nominatim_file = os.path.join(
            os.path.dirname(__file__), "data", "OSM_polygon.json"
        )
        self.import_restrictedarea(nominatim_file, 404)

        self.assertEqual(self.restricted_areas.count(), 0)

        self.assertIn(
            "Failed to fetch https://nominatim.openstreetmap.org/lookup after 1 attempt(s).",
            self.output,
        )

    def test_name_OSM(self):
        nominatim_file = os.path.join(
            os.path.dirname(__file__), "data", "OSM_polygon.json"
        )
        self.import_restrictedarea(nominatim_file, 200)

        self.assertEqual(
            self.restricted_areas[0].name,
            "Parc Naturel Régional des Pyrénées Ariégeoises",
        )


class TestCityOpenStreetMapParser(OpenStreetMapCityParser):
    provider = "OpenStreetMap"
    tags = [[{"boundary": "administrative"}, {"admin_level": "8"}]]
    code_tag = "ref:INSEE"


class OpenStreetMapCityParserTests(TestCase):
    @mock.patch("geotrek.common.parsers.requests.get")
    def import_cities(self, nominatim_file, status_code, mocked):
        def mocked_json_overpass():
            filename = os.path.join(os.path.dirname(__file__), "data", "city_OSM.json")
            with open(filename) as f:
                return json.load(f)

        def mocked_json_nominatim():
            filename = os.path.join(os.path.dirname(__file__), "data", nominatim_file)
            with open(filename) as f:
                return json.load(f)

        response1 = mock.Mock()
        response1.json = mocked_json_overpass
        response1.status_code = 200

        response2 = mock.Mock()
        response2.json = mocked_json_nominatim
        response2.status_code = status_code

        mocked.side_effect = [response1, response2]

        output = StringIO()
        call_command(
            "import",
            "geotrek.zoning.tests.test_parsers.TestCityOpenStreetMapParser",
            verbosity=2,
            stdout=output,
        )

        self.output = output.getvalue()
        self.cities = City.objects.order_by("pk").all()

    def test_multipolygon_OSM(self):
        nominatim_file = os.path.join(
            os.path.dirname(__file__), "data", "OSM_multipolygon.json"
        )
        self.import_cities(nominatim_file, 200)

        self.assertEqual(self.cities.count(), 1)
        self.assertEqual(type(self.cities[0].geom), MultiPolygon)
        self.assertEqual(len(self.cities[0].geom), 2)

        # test the first point of each polygon
        self.assertAlmostEqual(
            self.cities[0].geom.coords[0][0][0][0], 869953.433, places=2
        )
        self.assertAlmostEqual(
            self.cities[0].geom.coords[0][0][0][1], 6365109.915, places=2
        )

        self.assertAlmostEqual(
            self.cities[0].geom.coords[1][0][0][0], 872596.909, places=2
        )
        self.assertAlmostEqual(
            self.cities[0].geom.coords[1][0][0][1], 6367024.025, places=2
        )

    def test_polygon_OSM(self):
        nominatim_file = os.path.join(
            os.path.dirname(__file__), "data", "OSM_polygon.json"
        )
        self.import_cities(nominatim_file, 200)

        self.assertEqual(self.cities.count(), 1)
        self.assertEqual(type(self.cities[0].geom), MultiPolygon)
        self.assertEqual(len(self.cities[0].geom), 1)

        # test the first point of each polygon
        self.assertAlmostEqual(
            self.cities[0].geom.coords[0][0][0][0], 872596.909, places=2
        )
        self.assertAlmostEqual(
            self.cities[0].geom.coords[0][0][0][1], 6367024.025, places=2
        )

    def test_geom_does_not_exist(self):
        nominatim_file = os.path.join(
            os.path.dirname(__file__), "data", "OSM_polygon.json"
        )
        self.import_cities(nominatim_file, 404)

        self.assertEqual(self.cities.count(), 0)

        self.assertIn(
            "Failed to fetch https://nominatim.openstreetmap.org/lookup after 1 attempt(s).",
            self.output,
        )

    def test_create_OSM(self):
        nominatim_file = os.path.join(
            os.path.dirname(__file__), "data", "OSM_polygon.json"
        )
        self.import_cities(nominatim_file, 200)

        self.assertEqual(self.cities.count(), 1)

        self.assertEqual(self.cities[0].name, "Paizay-le-Sec")
        self.assertEqual(
            self.cities[0].code,
            "86187",
        )
