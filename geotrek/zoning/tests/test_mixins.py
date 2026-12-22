import datetime

from django.conf import settings
from django.test import TestCase
from freezegun import freeze_time

from geotrek.common.tests.factories import PracticeCategoryFactory
from geotrek.core.models import Path
from geotrek.core.tests.factories import PathFactory
from geotrek.outdoor.tests.factories import (
    CourseFactory,
    SiteFactory,
)
from geotrek.outdoor.tests.factories import (
    PracticeFactory as OutdoorPracticeFactory,
)
from geotrek.trekking.tests.factories import (
    PracticeFactory as TrekPracticeFactory,
)
from geotrek.trekking.tests.factories import (
    TrekFactory,
)
from geotrek.zoning.tests.factories import (
    CityFactory,
    DistrictFactory,
    RestrictedAreaFactory,
    VigilanceAreaFactory,
    VigilancePeriodFactory,
)


class ZoningPropertiesMixinTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.geom_1_wkt = (
            "SRID=2154;MULTIPOLYGON(((200000 300000, 900000 300000, 900000 1200000, 200000 1200000, "
            "200000 300000)))"
        )
        cls.geom_2_wkt = (
            "SRID=2154;MULTIPOLYGON(((900000 300000, 1100000 300000, 1100000 1200000, 900000 1200000, "
            "900000 300000)))"
        )
        cls.city = CityFactory.create(geom=cls.geom_1_wkt)
        cls.district = DistrictFactory.create(geom=cls.geom_1_wkt)
        cls.area = RestrictedAreaFactory.create(geom=cls.geom_1_wkt)

        cls.category = PracticeCategoryFactory.create()
        cls.other_category = PracticeCategoryFactory.create()
        # Outdoor sites and courses default geom is GEOMETRYCOLLECTION(POINT(0 0))
        cls.geom_origin_wkt = (
            "SRID=2154;MULTIPOLYGON(((-1000 -1000, 1000 -1000, 1000 1000, "
            "-1000 1000, -1000 -1000)))"
        )

    def setUp(self) -> None:
        self.path = PathFactory.create(
            geom="SRID=2154;LINESTRING(200000 300000, 1100000 1200000)"
        )
        if settings.TREKKING_TOPOLOGY_ENABLED:
            self.trek = TrekFactory.create(paths=[self.path], published=False)
        else:
            self.trek = TrekFactory.create(
                geom="SRID=2154;LINESTRING(200000 300000, 1100000 1200000)",
                published=False,
            )

    def test_cities(self):
        city = CityFactory.create(published=False, geom=self.geom_2_wkt)

        self.assertListEqual(
            [c.name for c in self.path.cities], [self.city.name, city.name]
        )
        self.assertEqual(len(self.path.cities), 2)
        self.assertListEqual(
            [c.name for c in self.path.published_cities], [self.city.name, city.name]
        )
        self.assertEqual(len(self.path.published_cities), 2)

        self.assertListEqual(
            [c.name for c in self.trek.cities], [self.city.name, city.name]
        )
        self.assertEqual(len(self.trek.cities), 2)
        self.assertListEqual(
            [c.name for c in self.trek.published_cities],
            [self.city.name],
        )
        self.assertEqual(len(self.trek.published_cities), 1)

        # Check reverse order
        self.path.reverse()
        self.path.save()
        path = Path.objects.get(pk=self.path.pk)

        self.assertListEqual([c.name for c in path.cities], [city.name, self.city.name])
        self.assertEqual(len(path.cities), 2)
        self.assertListEqual(
            [c.name for c in path.published_cities], [city.name, self.city.name]
        )
        self.assertEqual(len(path.published_cities), 2)

    def test_districts(self):
        district = DistrictFactory.create(published=False, geom=self.geom_2_wkt)

        self.assertListEqual(
            [d.name for d in self.path.districts], [self.district.name, district.name]
        )
        self.assertEqual(len(self.path.districts), 2)
        self.assertListEqual(
            [d.name for d in self.path.published_districts],
            [self.district.name, district.name],
        )
        self.assertEqual(len(self.path.published_districts), 2)

        self.assertListEqual(
            [d.name for d in self.trek.districts], [self.district.name, district.name]
        )
        self.assertEqual(len(self.trek.districts), 2)
        self.assertListEqual(
            [d.name for d in self.trek.published_districts], [self.district.name]
        )
        self.assertEqual(len(self.trek.published_districts), 1)

        # Check reverse order
        self.path.reverse()
        self.path.save()
        path = Path.objects.get(pk=self.path.pk)

        self.assertListEqual(
            [d.name for d in path.published_districts],
            [district.name, self.district.name],
        )
        self.assertEqual(len(path.districts), 2)
        self.assertListEqual(
            [d.name for d in path.published_districts],
            [district.name, self.district.name],
        )
        self.assertEqual(len(path.published_districts), 2)

    def test_areas(self):
        area = RestrictedAreaFactory.create(published=False, geom=self.geom_2_wkt)

        self.assertListEqual([a.pk for a in self.path.areas], [self.area.pk, area.pk])
        self.assertEqual(len(self.path.areas), 2)

        self.assertListEqual(
            [a.pk for a in self.path.published_areas], [self.area.pk, area.pk]
        )
        self.assertEqual(len(self.path.published_areas), 2)

        self.assertListEqual([a.pk for a in self.trek.areas], [self.area.pk, area.pk])
        self.assertEqual(len(self.trek.areas), 2)

        self.assertListEqual([a.pk for a in self.trek.published_areas], [self.area.pk])
        self.assertEqual(len(self.trek.published_areas), 1)

        # Check reverse order
        self.path.reverse()
        self.path.save()

        path = Path.objects.get(pk=self.path.pk)

        self.assertListEqual([a.pk for a in path.areas], [area.pk, self.area.pk])
        self.assertEqual(len(path.areas), 2)
        self.assertListEqual(
            [a.pk for a in path.published_areas], [area.pk, self.area.pk]
        )
        self.assertEqual(len(path.published_areas), 2)

    @freeze_time("2026-10-20")
    def test_vigilance_areas(self):
        period1 = VigilancePeriodFactory.create(
            start_date=datetime.date(2026, 10, 19),
            end_date=None,
        )
        period2 = VigilancePeriodFactory.create(
            start_date=datetime.date(2026, 10, 10),
            end_date=datetime.date(2026, 10, 19),
        )
        va_active = VigilanceAreaFactory.create(
            geom=self.geom_1_wkt,
            periods=[period1],
            published=True,
        )
        va_unpublished = VigilanceAreaFactory.create(
            geom=self.geom_1_wkt,
            periods=[period1],
            published=False,
        )
        va_finished = VigilanceAreaFactory.create(
            geom=self.geom_1_wkt,
            periods=[period2],
            published=True,
        )

        vigilance_areas = self.path.vigilance_areas
        self.assertIn(va_active, vigilance_areas)
        self.assertIn(va_unpublished, vigilance_areas)
        self.assertNotIn(va_finished, vigilance_areas)

        published_va = self.trek.published_vigilance_areas
        self.assertIn(va_active, published_va)
        self.assertNotIn(va_unpublished, published_va)
        self.assertNotIn(va_finished, published_va)

        self.assertEqual(len(self.path.get_vigilance_areas()), 2)

    def test_vigilance_areas_no_geom(self):
        self.path.geom = None
        self.assertEqual(list(self.path.get_vigilance_areas()), [])

    def create_vigilance_areas(self, geom):
        """Create vigilance areas intersecting ``geom``: one for each practice
        category, one applying to all practices, and one far away from ``geom``
        (to check the spatial intersection is still applied).
        """
        va_category = VigilanceAreaFactory.create(geom=geom, periods=[])
        va_category.practice_categories.set([self.category])
        va_other_category = VigilanceAreaFactory.create(geom=geom, periods=[])
        va_other_category.practice_categories.set([self.other_category])
        va_all_practices = VigilanceAreaFactory.create(geom=geom, periods=[])
        va_far_away = VigilanceAreaFactory.create(
            geom=(
                "SRID=2154;MULTIPOLYGON(((2000000 2000000, 2000100 2000000, "
                "2000100 2000100, 2000000 2000100, 2000000 2000000)))"
            ),
            periods=[],
        )
        return va_category, va_other_category, va_all_practices, va_far_away

    def assertVigilanceAreas(self, obj, expected):
        """Strict equality: also proves the far away area is excluded."""
        self.assertEqual(
            {va.pk for va in obj.vigilance_areas},
            {va.pk for va in expected},
        )

    def test_vigilance_areas_for_trek_with_practice_and_category(self):
        practice = TrekPracticeFactory.create(practice_category=self.category)
        self.trek.practice = practice
        self.trek.save()

        va_category, _va_other, va_all, _va_far = self.create_vigilance_areas(
            self.geom_1_wkt
        )

        self.assertVigilanceAreas(self.trek, [va_category, va_all])

    def test_vigilance_areas_for_site_with_practice_without_category(self):
        practice = OutdoorPracticeFactory.create(practice_category=None)
        site = SiteFactory.create(practice=practice)

        va_category, va_other, va_all, _va_far = self.create_vigilance_areas(
            self.geom_origin_wkt
        )

        self.assertVigilanceAreas(site, [va_category, va_other, va_all])

    def test_vigilance_areas_for_site_without_practice(self):
        site = SiteFactory.create(practice=None)

        va_category, va_other, va_all, _va_far = self.create_vigilance_areas(
            self.geom_origin_wkt
        )

        self.assertVigilanceAreas(site, [va_category, va_other, va_all])

    def test_vigilance_areas_for_object_without_practice_field(self):
        va_category, va_other, va_all, _va_far = self.create_vigilance_areas(
            self.geom_1_wkt
        )

        self.assertVigilanceAreas(self.path, [va_category, va_other, va_all])

    def test_vigilance_areas_for_course_with_categorized_practice_on_parent_sites(self):
        practice = OutdoorPracticeFactory.create(practice_category=self.category)
        site = SiteFactory.create(practice=practice)
        course = CourseFactory.create(parent_sites=[site])

        va_category, _va_other, va_all, _va_far = self.create_vigilance_areas(
            self.geom_origin_wkt
        )

        self.assertVigilanceAreas(course, [va_category, va_all])

    def test_vigilance_areas_for_course_with_uncategorized_practice_on_parent_sites(
        self,
    ):
        practice = OutdoorPracticeFactory.create(practice_category=None)
        site = SiteFactory.create(practice=practice)
        course = CourseFactory.create(parent_sites=[site])

        va_category, va_other, va_all, _va_far = self.create_vigilance_areas(
            self.geom_origin_wkt
        )

        self.assertVigilanceAreas(course, [va_category, va_other, va_all])

    def test_vigilance_areas_for_course_without_practice_on_parent_sites(self):
        site = SiteFactory.create(practice=None)
        course = CourseFactory.create(parent_sites=[site])

        va_category, va_other, va_all, _va_far = self.create_vigilance_areas(
            self.geom_origin_wkt
        )

        self.assertVigilanceAreas(course, [va_category, va_other, va_all])
