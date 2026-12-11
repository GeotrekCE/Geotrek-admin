import factory

from geotrek.authent.tests.factories import UserFactory
from geotrek.common.models import Attachment
from geotrek.common.utils.testdata import (
    get_dummy_uploaded_file,
    get_dummy_uploaded_image_svg,
)

from .. import models


class OrganismFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = models.Organism

    organism = factory.Sequence(lambda n: f"Organism {n}")


class FileTypeFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = models.FileType

    type = factory.Sequence(lambda n: f"FileType {n}")


class LicenseFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = models.License

    label = factory.Sequence(lambda n: f"License {n}")


class AttachmentFactory(factory.django.DjangoModelFactory):
    """
    Create an attachment. You must provide an 'obj' keywords,
    the object (saved in db) to which the attachment will be bound.
    """

    class Meta:
        model = Attachment

    attachment_file = get_dummy_uploaded_file()
    filetype = factory.SubFactory(FileTypeFactory)
    license = factory.SubFactory(LicenseFactory)

    creator = factory.SubFactory(UserFactory)
    title = factory.Sequence("Title {0}".format)
    legend = factory.Sequence("Legend {0}".format)


class AttachmentImageFactory(AttachmentFactory):
    attachment_file = factory.django.ImageField()
    is_image = True

    class Meta:
        model = Attachment


class AttachmentPictoSVGFactory(AttachmentFactory):
    attachment_file = get_dummy_uploaded_image_svg()

    class Meta:
        model = Attachment


class ThemeFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = models.Theme

    label = factory.Sequence(lambda n: f"Theme {n}")
    pictogram = factory.django.ImageField()


class RecordSourceFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = models.RecordSource

    name = factory.Sequence(lambda n: f"Record source {n}")
    website = "http://geotrek.fr"
    pictogram = factory.django.ImageField()


class TargetPortalFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = models.TargetPortal

    name = factory.Sequence(lambda n: f"Target Portal {n}")
    website = factory.Sequence(lambda n: f"http://geotrek-rando-{n}.fr")


class ReservationSystemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = models.ReservationSystem

    name = factory.Sequence(lambda n: f"Reservation system {n}")


class LabelFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = models.Label

    name = "Label"
    pictogram = factory.django.ImageField()
    advice = "Advice label"
    filter = True
    published = True


class AttachmentAccessibilityFactory(factory.django.DjangoModelFactory):
    """
    Create an attachment. You must provide an 'obj' keywords,
    the object (saved in db) to which the attachment will be bound.
    """

    class Meta:
        model = models.AccessibilityAttachment

    attachment_accessibility_file = factory.django.ImageField()

    creator = factory.SubFactory(UserFactory)
    title = factory.Sequence("Title {0}".format)
    legend = factory.Sequence("Legend {0}".format)


class HDViewPointFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = models.HDViewPoint

    picture = factory.django.ImageField()
    title = "A title"
    author = "An author"
    legend = "Something"
    geom = "SRID=2154;POINT(0 0)"
    annotations = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [7997.087502861313, 6997.090981210413],
                            [7997.087502861313, 6456.7472299480705],
                            [8631.090837675794, 6456.7472299480705],
                            [8631.090837675794, 6997.090981210413],
                            [7997.087502861313, 6997.090981210413],
                        ]
                    ],
                },
                "properties": {
                    "annotationType": "ellipse",
                    "name": "Ellipse 1",
                    "annotationId": 1,
                },
            }
        ],
    }


class AccessMeanFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = models.AccessMean

    label = factory.Sequence(lambda n: f"Acces mean {n}")


class AnnotationCategoryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = models.AnnotationCategory

    label = factory.Sequence(lambda n: f"Annotation Type {n}")
    pictogram = factory.django.ImageField()


class PracticeCategoryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = models.PracticeCategory

    name = factory.Sequence(lambda n: f"Practice category {n}")
