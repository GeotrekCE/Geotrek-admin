import datetime
import logging

import simplekml
from django.conf import settings
from django.contrib.gis.db import models
from django.contrib.gis.geos import GEOSGeometry, Polygon
from django.db.models import IntegerChoices
from django.db.models.functions import Now
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy
from mapentity.serializers import plain_text
from pyopenair.factory import wkt2openair

from geotrek.authent.models import StructureRelated
from geotrek.common.mixins.models import (
    AddPropertyMixin,
    ExternalSourceMixin,
    GeotrekMapEntityMixin,
    NoDeleteMixin,
    OptionalPictogramMixin,
    TimeStampedModelMixin,
    get_uuid_duplication,
)
from geotrek.common.utils import classproperty, intersecting, queryset_or_model
from geotrek.core.models import Topology, Trail, simplify_coords
from geotrek.diving.models import Dive
from geotrek.infrastructure.models import Infrastructure
from geotrek.land.models import (
    CirculationEdge,
    CompetenceEdge,
    LandEdge,
    PhysicalEdge,
    SignageManagementEdge,
    WorkManagementEdge,
)
from geotrek.maintenance.models import Intervention
from geotrek.outdoor import models as outdoor_models
from geotrek.sensitivity.helpers import openair_atimes_concat
from geotrek.sensitivity.managers import SensitiveAreaManager
from geotrek.signage.models import Signage
from geotrek.tourism import models as tourism_models
from geotrek.trekking import models as trekking_models

logger = logging.getLogger(__name__)


class Rule(TimeStampedModelMixin, OptionalPictogramMixin):
    code = models.CharField(
        verbose_name=_("Code"), max_length=50, unique=True, blank=True, null=True
    )
    name = models.CharField(verbose_name=_("Name"), max_length=128, unique=True)
    description = models.TextField(verbose_name=_("Description"), blank=True)
    url = models.URLField(blank=True, verbose_name="URL")

    class Meta:
        verbose_name = _("Rule")
        verbose_name_plural = _("Rules")
        ordering = ["name"]

    def __str__(self):
        return self.name


class SportPractice(TimeStampedModelMixin, models.Model):
    name = models.CharField(max_length=250, verbose_name=_("Name"))

    class Meta:
        ordering = ["name"]
        verbose_name = _("Sport practice")
        verbose_name_plural = _("Sport practices")

    def __str__(self):
        return self.name


class Species(TimeStampedModelMixin, OptionalPictogramMixin):
    class CategoryChoices(IntegerChoices):
        SPECIES = 1, pgettext_lazy("Singular", "Species")
        REGULATORY = 2, _("Regulatory")

    name = models.CharField(max_length=250, verbose_name=_("Name"))
    # TODO: we should replace these 12 fields by a unique JSONField
    period01 = models.BooleanField(default=False, verbose_name=_("January"))
    period02 = models.BooleanField(default=False, verbose_name=_("February"))
    period03 = models.BooleanField(default=False, verbose_name=_("March"))
    period04 = models.BooleanField(default=False, verbose_name=_("April"))
    period05 = models.BooleanField(default=False, verbose_name=_("May"))
    period06 = models.BooleanField(default=False, verbose_name=_("June"))
    period07 = models.BooleanField(default=False, verbose_name=_("July"))
    period08 = models.BooleanField(default=False, verbose_name=_("August"))
    period09 = models.BooleanField(default=False, verbose_name=_("September"))
    period10 = models.BooleanField(default=False, verbose_name=_("October"))
    period11 = models.BooleanField(default=False, verbose_name=_("November"))
    period12 = models.BooleanField(default=False, verbose_name=_("Decembre"))
    practices = models.ManyToManyField(SportPractice, verbose_name=_("Sport practices"))
    url = models.URLField(blank=True, verbose_name="URL")
    radius = models.IntegerField(
        blank=True, null=True, verbose_name=_("Bubble radius"), help_text=_("meters")
    )
    category = models.IntegerField(
        verbose_name=_("Category"),
        editable=False,
        default=CategoryChoices.SPECIES,
        choices=CategoryChoices,
    )
    eid = models.CharField(
        verbose_name=_("External id"), max_length=1024, blank=True, null=True
    )

    class Meta:
        ordering = ["name"]
        verbose_name = pgettext_lazy("Singular", "Species")
        verbose_name_plural = _("Species")

    def __str__(self):
        return self.name

    def pretty_period(self):
        return ", ".join(
            [
                str(self._meta.get_field(f"period{p:02}").verbose_name)
                for p in range(1, 13)
                if getattr(self, f"period{p:02}")
            ]
        )

    def pretty_practices(self):
        return ", ".join([str(practice) for practice in self.practices.all()])

    def save(self, *args, **kwargs):
        radius_changed = False
        if self.pk:
            old_radius = (
                Species.objects.filter(pk=self.pk)
                .values_list("radius", flat=True)
                .first()
            )
            radius_changed = old_radius != self.radius
        super().save(*args, **kwargs)
        if radius_changed:
            # Invalidate MVT/GeoJSON caches when species radius changes
            SensitiveArea.objects.filter(species=self).update(date_update=Now())


class SensitiveArea(
    GeotrekMapEntityMixin,
    StructureRelated,
    TimeStampedModelMixin,
    NoDeleteMixin,
    AddPropertyMixin,
    ExternalSourceMixin,
):
    geom = models.GeometryField(srid=settings.SRID)
    geom_buffered = models.GeometryField(srid=settings.SRID, editable=False)
    species = models.ForeignKey(
        Species, verbose_name=_("Species or regulatory area"), on_delete=models.PROTECT
    )
    published = models.BooleanField(
        verbose_name=_("Published"),
        default=False,
        help_text=_("Visible on Geotrek-rando"),
    )
    publication_date = models.DateField(
        verbose_name=_("Publication date"), null=True, blank=True, editable=False
    )
    description = models.TextField(verbose_name=_("Description"), blank=True)
    contact = models.TextField(verbose_name=_("Contact"), blank=True)
    rules = models.ManyToManyField(Rule, verbose_name=_("Rules"), blank=True)

    objects = SensitiveAreaManager()

    elements_duplication = {"attachments": {"uuid": get_uuid_duplication}}

    # Name of the property on other models to get related nearby sensitive areas
    related_near_objects_property_name = "sensitive_areas"

    class Meta:
        verbose_name = _("Sensitive area")
        verbose_name_plural = _("Sensitive areas")
        permissions = (("import_sensitivearea", "Can import Sensitive area"),)
        indexes = [*ExternalSourceMixin.Meta.indexes]

    def __str__(self):
        return self.species.name

    @property
    def radius(self):
        if self.species.radius is None:
            return settings.SENSITIVITY_DEFAULT_RADIUS
        return self.species.radius

    @classproperty
    def radius_verbose_name(cls):
        return _("Radius")

    @property
    def category_display(self):
        return self.species.get_category_display()

    @classproperty
    def category_verbose_name(cls):
        return _("Category")

    def reload(self):
        """
        Reload into instance all computed attributes in triggers.
        """
        if self.pk:
            # Update computed values
            fromdb = self.__class__.objects.get(pk=self.pk)
            self.geom_buffered = fromdb.geom_buffered
        return self

    def save(self, *args, **kwargs):
        if self.publication_date is None and self.published:
            self.publication_date = datetime.date.today()
        if self.publication_date is not None and not self.published:
            self.publication_date = None
        super().save(*args, **kwargs)
        self.reload()

    @property
    def any_published(self):
        return self.published

    @property
    def published_status(self):
        """Returns the publication status by language."""
        status = []
        for language in settings.MAPENTITY_CONFIG["TRANSLATED_LANGUAGES"]:
            status.append(
                {"lang": language[0], "language": language[1], "status": self.published}
            )
        return status

    @property
    def published_langs(self):
        """Returns languages in which the object is published."""
        if self.published:
            return [
                language[0]
                for language in settings.MAPENTITY_CONFIG["TRANSLATED_LANGUAGES"]
            ]
        else:
            return []

    @property
    def species_display(self):
        s = f'<a data-pk="{self.pk}" href="{self.get_detail_url()}" title="{self.species.name}">{self.species.name}</a>'
        if self.published:
            s = (
                '<span class="badge badge-success" title="{}">&#x2606;</span> '.format(
                    _("Published")
                )
                + s
            )
        return s

    @property
    def extent(self):
        return (
            self.geom.transform(settings.API_SRID, clone=True).extent
            if self.geom
            else None
        )

    @classmethod
    def latest_updated_with_count(cls, **kwargs):
        # Point buffers can extend into neighboring tiles beyond the raw point's tile.
        return super().latest_updated_with_count()

    def get_map_image_extent(self, srid=settings.API_SRID):
        geom = self.get_geom()
        if geom is None:
            return None
        if geom.geom_type == "Point" and self.radius > 0:
            geom = geom.buffer(self.radius, 16)
        else:
            geom = geom.clone()
        geom.transform(srid)
        return geom.extent

    def kml(self):
        """Exports sensitivearea into KML format"""
        kml = simplekml.Kml()
        geom = self.geom
        if geom.geom_type == "Point":
            geom = geom.buffer(
                self.species.radius or settings.SENSITIVITY_DEFAULT_RADIUS, 4
            )
        if self.species.radius:
            geometry = ()
            for coords in geom.coords[0]:
                coords += (self.species.radius,)
                geometry += (coords,)
            geom = GEOSGeometry(Polygon(geometry), srid=settings.SRID)
        geom = geom.transform(4326, clone=True)  # KML uses WGS84
        line = kml.newpolygon(
            name=self.species.name,
            description=plain_text(self.description),
            altitudemode=simplekml.AltitudeMode.relativetoground,
            outerboundaryis=simplify_coords(geom.coords[0]),
        )
        line.style.linestyle.color = simplekml.Color.red  # Red
        line.style.linestyle.width = 4  # pixels
        return kml.kml()

    def openair(self):
        """Exports sensitivearea into OpenAir format"""
        geom = self.geom
        if geom.geom_type == "Point":
            geom = geom.buffer(
                self.species.radius or settings.SENSITIVITY_DEFAULT_RADIUS, 4
            )
        geom = geom.transform(4326, clone=True)
        geom = geom.simplify(0.001, preserve_topology=True)
        other = {}
        other["*AUID"] = f"GUId=! UId=! Id=(Identifiant-GeoTrek-sentivity) {self.pk!s}"
        adescr = (self.species.name,)
        if self.publication_date:
            adescr += (f"(published on {self.publication_date.strftime('%d/%m/%Y')})",)
        other["*ADescr"] = " ".join(adescr)
        other["*ATimes"] = openair_atimes_concat(self)
        wkt = geom.wkt
        data = {
            "wkt": wkt,
            "an": self.species.name,
            "ac": "ZSM",
            "ah_unit": "m",
            "ah_alti": self.species.radius or settings.SENSITIVITY_DEFAULT_RADIUS,
            "ah_mode": "AGL",
            "al_mode": "SFC",
            # 'comment': self.species.name + ' (published on '+self.publication_date.strftime("%d/%m/%Y")+')',
            "other": other,
        }
        return wkt2openair(**data)

    def is_public(self):
        return self.published

    @property
    def pretty_period(self):
        return self.species.pretty_period()

    pretty_period_verbose_name = _("Period")

    @property
    def pretty_practices(self):
        return self.species.pretty_practices()

    pretty_practices_verbose_name = _("Practices")

    def distance(self, to_cls):
        """Distance to associate this site to another class"""
        return settings.SENSITIVE_AREA_INTERSECTION_MARGIN

    @classmethod
    def topology_sensitive_areas(cls, topology, queryset=None):
        return cls._near_sensitive_areas(topology, queryset).select_related("species")

    @classmethod
    def topology_published_sensitive_areas(cls, topology):
        return cls.topology_sensitive_areas(topology).filter(published=True)

    @classmethod
    def outdoor_sensitive_areas(cls, outdoor_obj, queryset=None):
        return cls._near_sensitive_areas(outdoor_obj, queryset)

    @classmethod
    def tourism_sensitive_areas(cls, tourism_obj, queryset=None):
        return cls._near_sensitive_areas(tourism_obj, queryset)

    @classmethod
    def _near_sensitive_areas(cls, obj, queryset):
        return intersecting(
            qs=queryset_or_model(queryset, cls),
            obj=obj,
            distance=0,
            ordering=False,
            field="geom_buffered",
        )


Topology.add_property(
    "sensitive_areas", SensitiveArea.topology_sensitive_areas, _("Sensitive areas")
)
Topology.add_property(
    "published_sensitive_areas",
    SensitiveArea.topology_published_sensitive_areas,
    _("Published sensitive areas"),
)
SensitiveArea.add_property(
    "trails", lambda self: intersecting(Trail, self, distance=0), _("Trails")
)
SensitiveArea.add_property(
    "infrastructures",
    lambda self: intersecting(Infrastructure, self, distance=0),
    _("Infrastructures"),
)
SensitiveArea.add_property(
    "signages", lambda self: intersecting(Signage, self, distance=0), _("Signages")
)
SensitiveArea.add_property(
    "interventions",
    lambda self: intersecting(Intervention, self, distance=0, field="geom_3d"),
    _("Interventions"),
)
SensitiveArea.add_property(
    "physical_edges",
    lambda self: intersecting(PhysicalEdge, self, distance=0, field="geom_3d"),
    _("Physical edges"),
)
SensitiveArea.add_property(
    "land_edges",
    lambda self: intersecting(LandEdge, self, distance=0, field="geom_3d"),
    _("Land edges"),
)
SensitiveArea.add_property(
    "competence_edges",
    lambda self: intersecting(CompetenceEdge, self, distance=0, field="geom_3d"),
    _("Competence edges"),
)
SensitiveArea.add_property(
    "work_edges",
    lambda self: intersecting(WorkManagementEdge, self, distance=0, field="geom_3d"),
    _("Work management edges"),
)
SensitiveArea.add_property(
    "signage_edges",
    lambda self: intersecting(SignageManagementEdge, self, distance=0, field="geom_3d"),
    _("Signage management edges"),
)
SensitiveArea.add_property(
    "circulation_edges",
    lambda self: intersecting(CirculationEdge, self, distance=0, field="geom_3d"),
    _("Circulation edges"),
)


SensitiveArea.add_property(
    "pois", lambda self: intersecting(trekking_models.POI, self, 0), _("POIs")
)
SensitiveArea.add_property(
    "treks", lambda self: intersecting(trekking_models.Trek, self, 0), _("Treks")
)
SensitiveArea.add_property(
    "services",
    lambda self: intersecting(trekking_models.Service, self, 0),
    _("Services"),
)

Dive.add_property(
    "sensitive_areas",
    lambda self: intersecting(
        SensitiveArea, self, distance=0, ordering=False, field="geom_buffered"
    ),
    _("Sensitive areas"),
)
Dive.add_property(
    "published_sensitive_areas",
    lambda self: intersecting(
        SensitiveArea, self, distance=0, ordering=False, field="geom_buffered"
    ).filter(published=True),
    _("Published sensitive areas"),
)
SensitiveArea.add_property(
    "dives", lambda self: intersecting(Dive, self, 0), _("Dives")
)
SensitiveArea.add_property(
    "published_dives",
    lambda self: intersecting(Dive, self, 0).filter(published=True),
    _("Published dives"),
)


tourism_models.TouristicContent.add_property(
    "sensitive_areas", SensitiveArea.tourism_sensitive_areas, _("Sensitive areas")
)
tourism_models.TouristicContent.add_property(
    "published_sensitive_areas",
    lambda self: intersecting(
        SensitiveArea, self, distance=0, ordering=False, field="geom_buffered"
    ).filter(published=True),
    _("Published sensitive areas"),
)
tourism_models.TouristicEvent.add_property(
    "sensitive_areas", SensitiveArea.tourism_sensitive_areas, _("Sensitive areas")
)
tourism_models.TouristicEvent.add_property(
    "published_sensitive_areas",
    lambda self: intersecting(
        SensitiveArea, self, distance=0, ordering=False, field="geom_buffered"
    ).filter(published=True),
    _("Published sensitive areas"),
)

SensitiveArea.add_property(
    "touristic_contents",
    lambda self: intersecting(tourism_models.TouristicContent, self, 0),
    _("Touristic contents"),
)
SensitiveArea.add_property(
    "published_touristic_contents",
    lambda self: intersecting(tourism_models.TouristicContent, self, 0).filter(
        published=True
    ),
    _("Published touristic contents"),
)
SensitiveArea.add_property(
    "touristic_events",
    lambda self: intersecting(tourism_models.TouristicEvent, self, 0),
    _("Touristic events"),
)
SensitiveArea.add_property(
    "published_touristic_events",
    lambda self: intersecting(tourism_models.TouristicEvent, self, 0).filter(
        published=True
    ),
    _("Published touristic events"),
)


outdoor_models.Site.add_property(
    "sensitive_areas", SensitiveArea.outdoor_sensitive_areas, _("Sensitive areas")
)
outdoor_models.Site.add_property(
    "published_sensitive_areas",
    lambda self: intersecting(
        SensitiveArea, self, distance=0, ordering=False, field="geom_buffered"
    ).filter(published=True),
    _("Published sensitive areas"),
)
outdoor_models.Course.add_property(
    "sensitive_areas", SensitiveArea.outdoor_sensitive_areas, _("Sensitive areas")
)
outdoor_models.Course.add_property(
    "published_sensitive_areas",
    lambda self: intersecting(
        SensitiveArea, self, distance=0, ordering=False, field="geom_buffered"
    ).filter(published=True),
    _("Published sensitive areas"),
)

SensitiveArea.add_property(
    "sites",
    lambda self: intersecting(outdoor_models.Site, self),
    _("Touristic contents"),
)
SensitiveArea.add_property(
    "published_sites",
    lambda self: intersecting(outdoor_models.Site, self).filter(published=True),
    _("Published touristic contents"),
)
SensitiveArea.add_property(
    "courses",
    lambda self: intersecting(outdoor_models.Course, self),
    _("Touristic events"),
)
SensitiveArea.add_property(
    "published_courses",
    lambda self: intersecting(outdoor_models.Course, self).filter(published=True),
    _("Published touristic events"),
)


SensitiveArea.add_property(
    "sensitive_areas",
    lambda self: intersecting(SensitiveArea, self, 0),
    _("Sensitive areas"),
)
SensitiveArea.add_property(
    "published_sensitive_areas",
    lambda self: intersecting(SensitiveArea, self, 0).filter(published=True),
    _("Published sensitive areas"),
)
