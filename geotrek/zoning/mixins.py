import hashlib

from django.apps import apps
from django.core.cache import cache
from django.db.models import Q
from django.utils.functional import cached_property
from django.utils.translation import gettext_lazy as _

from geotrek.common.utils import intersecting, uniquify

from ..common.models import PracticeCategory
from .models import City, District, RestrictedArea, VigilanceArea


class ZoningPropertiesMixin:
    areas_verbose_name = _("Restricted areas")

    @property
    def zoning_property(self):
        return self

    def get_areas(self):
        return uniquify(
            intersecting(
                RestrictedArea, self.zoning_property, distance=0, defer=("geom",)
            ).select_related("area_type")
        )

    @property
    def areas(self):
        last_update_and_count = RestrictedArea.last_update_and_count
        last_update_iso_format = (
            last_update_and_count["last_update"].isoformat()
            if last_update_and_count["last_update"]
            else "no-data"
        )
        count = last_update_and_count["count"]
        cache_string = f"areas:{self.pk}:{self.date_update.isoformat()}:{last_update_iso_format}:{count}"
        cache_key = hashlib.md5(cache_string.encode("utf-8")).hexdigest()
        if cache_key in cache:
            return cache.get(cache_key)
        areas = self.get_areas()
        cache.set(cache_key, areas)
        return areas

    def get_districts(self):
        return uniquify(
            intersecting(District, self.zoning_property, distance=0, defer=("geom",))
        )

    @property
    def districts(self):
        last_update_and_count = District.last_update_and_count
        last_update_iso_format = (
            last_update_and_count["last_update"].isoformat()
            if last_update_and_count["last_update"]
            else "no-data"
        )
        count = last_update_and_count["count"]
        cache_string = f"districts:{self.pk}:{self.date_update.isoformat()}:{last_update_iso_format}:{count}"
        cache_key = hashlib.md5(cache_string.encode("utf-8")).hexdigest()
        if cache_key in cache:
            return cache.get(cache_key)
        districts = self.get_districts()
        cache.set(cache_key, districts)
        return districts

    def get_cities(self):
        return uniquify(
            intersecting(City, self.zoning_property, distance=0, defer=("geom",))
        )

    @property
    def cities(self):
        last_update_and_count = City.last_update_and_count
        last_update_iso_format = (
            last_update_and_count["last_update"].isoformat()
            if last_update_and_count["last_update"]
            else "no-data"
        )
        count = last_update_and_count["count"]
        cache_string = f"cities:{self.pk}:{self.date_update.isoformat()}:{last_update_iso_format}:{count}"
        cache_key = hashlib.md5(cache_string.encode("utf-8")).hexdigest()
        data = cache.get(cache_key)
        if data:
            return data

        cities = self.get_cities()
        cache.set(cache_key, cities)
        return cities

    @cached_property
    def published_areas(self):
        if not hasattr(self, "published"):
            return self.areas
        return [area for area in self.areas if area.published]

    @cached_property
    def published_districts(self):
        if not hasattr(self, "published"):
            return self.districts
        return [district for district in self.districts if district.published]

    @cached_property
    def published_cities(self):
        if not hasattr(self, "published"):
            return self.cities
        return [city for city in self.cities if city.published]

    def get_practice_categories_ids(self):
        """Return the practice categories the object is related to.

        Possible cases:

        - The object has a ``practice`` field:

          - the practice is set and belongs to a practice category: return the
            id of that category;
          - the practice is not set, or does not belong to any practice
            category: return all the practice categories.

        - The object is an outdoor course, which takes its practices from its
          parent sites:

          - at least one parent site has a practice belonging to a practice
            category: return the ids of those categories;
          - no parent site has such a practice: return all the practice
            categories.

        - The object is anything else: return all the practice categories.
        """
        practice = getattr(self, "practice", None)
        category_id = getattr(practice, "practice_category_id", None)
        if category_id is not None:
            return [category_id]

        # The outdoor module is optional: it is only in INSTALLED_APPS when
        # enabled in custom settings, so importing it unconditionally would
        # raise a RuntimeError on installations without it.
        if apps.is_installed("geotrek.outdoor"):
            from geotrek.outdoor.models import Course

            if isinstance(self, Course):
                categories_ids = (
                    self.parent_sites.exclude(practice__isnull=True)
                    .exclude(practice__practice_category__isnull=True)
                    .values_list("practice__practice_category_id", flat=True)
                )
                if categories_ids:
                    return categories_ids

        return PracticeCategory.objects.all().values_list("id", flat=True)

    def get_vigilance_areas(self):
        if self.geom:
            qs = VigilanceArea.objects.exclude(finished=True)
            qs = qs.filter(geom__intersects=self.geom)

            category_ids = self.get_practice_categories_ids()
            qs = qs.filter(
                Q(practice_categories__in=category_ids)
                | Q(practice_categories__isnull=True)
            ).distinct()
        else:
            qs = VigilanceArea.objects.none()

        return qs

    @cached_property
    def vigilance_areas(self):
        return self.get_vigilance_areas()

    @cached_property
    def published_vigilance_areas(self):
        return [area for area in self.vigilance_areas if area.published]
