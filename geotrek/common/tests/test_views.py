import os
import shutil
import tempfile
from copy import deepcopy
from io import StringIO
from unittest import mock

import mercantile
import redis
from django.conf import settings
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.contrib.gis.geos import Point
from django.core.files import File
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.test.utils import override_settings
from django.urls import reverse
from django_celery_results.models import TaskResult
from mapentity.helpers import api_bbox
from mapentity.tests import SuperUserFactory
from mapentity.tests.factories import UserFactory
from mapentity.views.generic import MapEntityList

import geotrek.trekking.parsers  # noqa  # noqa
from geotrek.authent.models import Structure
from geotrek.authent.tests.base import AuthentFixturesMixin
from geotrek.authent.tests.factories import StructureFactory, UserProfileFactory
from geotrek.common.forms import HDViewPointAnnotationForm
from geotrek.common.mixins.views import CustomColumnsMixin
from geotrek.common.models import AccessMean, FileType, HDViewPoint, Organism
from geotrek.common.parsers import Parser
from geotrek.common.tasks import import_datas
from geotrek.common.tests.factories import (
    AccessMeanFactory,
    AttachmentFactory,
    HDViewPointFactory,
    LicenseFactory,
    OrganismFactory,
    TargetPortalFactory,
)
from geotrek.common.utils.testdata import get_dummy_uploaded_image
from geotrek.core.models import Path
from geotrek.feedback.models import Report
from geotrek.infrastructure.models import Infrastructure
from geotrek.maintenance.models import Intervention
from geotrek.signage.models import Signage
from geotrek.trekking.models import Trek
from geotrek.trekking.tests.factories import TrekFactory


class DocumentPublicPortalTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.portal_1 = TargetPortalFactory.create()
        cls.portal_2 = TargetPortalFactory.create()
        cls.trek = TrekFactory.create()
        cls.trek.portal.add(cls.portal_1)

    def init_temp_directory(self):
        settings_template = deepcopy(settings.TEMPLATES)

        dirs = list(settings_template[1]["DIRS"])
        self.temp_directory = tempfile.mkdtemp()
        shutil.copytree(
            os.path.join(
                "geotrek", "common", "tests", "data", "templates_portal", "trekking"
            ),
            os.path.join(self.temp_directory, "trekking"),
        )
        shutil.move(
            os.path.join(self.temp_directory, "trekking", "portal"),
            os.path.join(self.temp_directory, "trekking", f"portal_{self.portal_1.pk}"),
        )
        dirs[0] = self.temp_directory
        new_dir_template = tuple(dirs)
        settings_template[1]["DIRS"] = new_dir_template
        return settings_template

    @mock.patch("mapentity.helpers.requests.get")
    def test_trek_document_portal(self, mock_request_get):
        mock_request_get.return_value.status_code = 200
        mock_request_get.return_value.content = b"xxx"

        with override_settings(TEMPLATES=self.init_temp_directory()):
            response = self.client.get(
                reverse(
                    "trekking:trek_printable",
                    kwargs={
                        "lang": "fr",
                        "pk": self.trek.pk,
                        "slug": self.trek.slug,
                    },
                ),
                {"portal": self.portal_1.pk},
            )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response,
            template_name=f"trekking/portal_{self.portal_1.pk}/trek_public_pdf.css",
        )
        self.assertTemplateUsed(
            response,
            template_name=f"trekking/portal_{self.portal_1.pk}/trek_public_pdf.html",
        )
        self.assertTemplateUsed(response, template_name="trekking/trek_public_pdf.html")
        self.assertTemplateUsed(
            response, template_name="trekking/trek_public_pdf_base.html"
        )

    @mock.patch("mapentity.helpers.requests.get")
    def test_trek_document_booklet_portal(self, mock_request_get):
        mock_request_get.return_value.status_code = 200
        mock_request_get.return_value.content = b"xxx"

        with override_settings(TEMPLATES=self.init_temp_directory()):
            response = self.client.get(
                reverse(
                    "trekking:trek_booklet_printable",
                    kwargs={
                        "lang": "fr",
                        "pk": self.trek.pk,
                        "slug": self.trek.slug,
                    },
                ),
                {"portal": self.portal_1.pk},
            )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response,
            template_name=f"trekking/portal_{self.portal_1.pk}/trek_public_booklet_pdf.html",
        )
        self.assertTemplateUsed(
            response, template_name="trekking/trek_public_booklet_pdf.html"
        )
        self.assertTemplateUsed(
            response, template_name="trekking/trek_public_pdf_base.html"
        )

    @mock.patch("mapentity.helpers.requests.get")
    def test_trek_document_wrong_portal(self, mock_request_get):
        mock_request_get.return_value.status_code = 200
        mock_request_get.return_value.content = b"xxx"

        with override_settings(TEMPLATES=self.init_temp_directory()):
            response = self.client.get(
                reverse(
                    "trekking:trek_printable",
                    kwargs={
                        "lang": "fr",
                        "pk": self.trek.pk,
                        "slug": self.trek.slug,
                    },
                ),
                {"portal": self.portal_2.pk},
            )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateNotUsed(
            response,
            template_name=f"trekking/portal_{self.portal_1.pk}/trek_public_pdf.css",
        )
        self.assertTemplateNotUsed(
            response,
            template_name=f"trekking/portal_{self.portal_1.pk}/trek_public_pdf.html",
        )
        self.assertTemplateUsed(response, template_name="trekking/trek_public_pdf.html")
        self.assertTemplateUsed(
            response, template_name="trekking/trek_public_pdf_base.html"
        )

    def test_trek_document_public_topoguide_attachment_in_debug_mode(self):
        filetype = FileType.objects.create(type="Topoguide")
        AttachmentFactory.create(
            content_object=self.trek,
            filetype=filetype,
            attachment_file=SimpleUploadedFile("topoguide.pdf", b"PDF content"),
        )
        with override_settings(DEBUG=True):
            response = self.client.get(
                reverse(
                    "trekking:trek_printable",
                    kwargs={"lang": "fr", "pk": self.trek.pk, "slug": self.trek.slug},
                )
            )
            self.assertEqual(response.status_code, 200)

    def test_trek_document_public_unpublished_without_permission_returns_403(self):
        unpub_trek = TrekFactory.create(published=False)
        user = UserFactory.create()
        self.client.force_login(user)
        response = self.client.get(
            reverse(
                "trekking:trek_printable",
                kwargs={"lang": "fr", "pk": unpub_trek.pk, "slug": unpub_trek.slug},
            )
        )
        self.assertEqual(response.status_code, 403)


class ViewsTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = UserFactory.create()
        cls.super_user = SuperUserFactory()

    def setUp(self):
        self.client.force_login(user=self.user)

    def test_settings_json(self):
        url = reverse("common:settings_json")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)

    def test_admin_check_extents(self):
        """Admin can access to extents view"""
        url = reverse("common:check_extents")
        self.client.force_login(self.super_user)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)

    def test_simple_user_check_extents(self):
        """Simple user can't access to extents view"""
        url = reverse("common:check_extents")
        self.client.force_login(self.user)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)

    @override_settings(COLUMNS_LISTS={})
    @mock.patch("geotrek.common.mixins.views.logger")
    def test_custom_columns_mixin_error_log(self, mock_logger):
        # Create view where columns fields are omitted
        class MissingColumns(CustomColumnsMixin, MapEntityList):
            model = Path

        MissingColumns()
        # Assert logger raises error message
        message = "Cannot build columns for class MissingColumns.\nPlease define on this class either : \n  - a field 'columns'\nOR \n  - two fields 'mandatory_columns' AND 'default_extra_columns'"
        mock_logger.error.assert_called_with(message)

    def test_last_list(self):
        response = self.client.get(reverse("home"))
        self.assertRedirects(
            response, reverse("trekking:trek_list"), fetch_redirect_response=False
        )
        self.client.force_login(self.super_user)
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 302)
        session = self.client.session
        session["last_list"] = reverse("trekking:trek_list")
        session.save()
        response = self.client.get(reverse("home"))
        self.assertRedirects(
            response, reverse("trekking:trek_list"), fetch_redirect_response=False
        )


class ViewsImportTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = UserFactory()
        cls.super_user = SuperUserFactory()

    def setUp(self):
        self.client.force_login(user=self.user)

    def test_import_form_access(self):
        self.client.force_login(user=self.super_user)
        url = reverse("common:import_dataset")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Cities")

    def test_import_form_access_other_language(self):
        self.client.force_login(user=self.super_user)
        url = reverse("common:import_dataset")
        response = self.client.get(url, headers={"accept-language": "fr"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Communes")

    @mock.patch("geotrek.common.views.celery_app.control.inspect")
    def test_import_update_access(self, mock_inspect):

        self.client.force_login(user=self.user)
        TaskResult.objects.create(
            task_id="task-1",
            status="SUCCESS",
            result='{"name": "geotrek.common.import-file"}',
        )
        mock_inspect.return_value.reserved.return_value = {
            "celery@geotrek": [
                {
                    "id": "task-2",
                    "name": "geotrek.common.import-file",
                    "args": "('Parser', '/tmp/file.shp')",
                },
                {
                    "id": "task-3",
                    "name": "geotrek.common.import-web",
                    "args": "('Parser',)",
                },
            ]
        }
        url = reverse("common:import_update_json")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 3)
        mock_inspect.return_value.reserved.side_effect = (
            redis.exceptions.ConnectionError()
        )
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)

    @mock.patch("geotrek.common.views.import_datas.delay")
    def test_import_from_file_good_zip_file(self, mock_delay):
        self.client.force_login(user=self.super_user)

        with open("geotrek/common/tests/data/test.zip", "rb") as real_archive:
            uploaded = SimpleUploadedFile(
                "trek.zip", real_archive.read(), content_type="application/zip"
            )
            url = reverse("common:import_dataset")
            choices = {
                choice: id_choice
                for id_choice, choice in self.client.get(url)
                .context["form"]
                .fields["parser"]
                .choices
            }
            response_real = self.client.post(
                url,
                {
                    "upload-file": "Upload",
                    "with-file-parser": choices["Cities"],
                    "with-file-file": uploaded,
                    "with-file-encoding": "UTF-8",
                },
            )
            self.assertEqual(response_real.status_code, 200)
            self.assertNotContains(response_real, "File must be of ZIP type.")
            self.assertTrue(mock_delay.called)

        with mock.patch(
            "geotrek.common.views.import_file",
            side_effect=UnicodeDecodeError("utf-8", b"", 0, 1, "bad"),
        ):
            fake_file = SimpleUploadedFile("file.doc", b"content")
            response_err = self.client.post(
                url,
                {
                    "upload-file": "Upload",
                    "with-file-parser": choices["Cities"],
                    "with-file-file": fake_file,
                    "with-file-encoding": "UTF-8",
                },
            )
            self.assertEqual(response_err.status_code, 200)
            self.assertTrue(response_err.context["encoding_error"])

    @mock.patch("geotrek.common.tasks.current_task")
    @mock.patch("geotrek.common.tasks.import_datas.delay")
    @mock.patch("sys.stdout", new_callable=StringIO)
    def test_import_from_file_good_geojson_file(
        self, mocked_stdout, mocked, mocked_current_task
    ):
        self.client.force_login(user=self.super_user)
        FileType.objects.create(type="Photographie")
        mocked.side_effect = import_datas
        mocked_current_task.request.id = "1"
        with open("geotrek/common/tests/data/test.geojson", "rb") as geojson:
            url = reverse("common:import_dataset")
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200)
            self.assertIn("id_with-file-file", resp.content.decode("utf-8"))
            choices = {
                choice: id_choice
                for id_choice, choice in self.client.get(url)
                .context["form"]
                .fields["parser"]
                .choices
            }
            response_real = self.client.post(
                url,
                {
                    "upload-file": "Upload",
                    "with-file-parser": choices["Import trek"],
                    "with-file-file": geojson,
                    "with-file-encoding": "UTF-8",
                },
            )
            self.assertEqual(response_real.status_code, 200)
        self.assertEqual(Trek.objects.count(), 1)

    @mock.patch("geotrek.common.tasks.import_datas.delay")
    def test_import_from_file_bad_file(self, mocked):
        self.client.force_login(user=self.super_user)

        Parser.label = "Test"

        fake_archive = SimpleUploadedFile(
            "file.doc", b"file_content", content_type="application/msword"
        )
        url = reverse("common:import_dataset")
        choices = {
            choice: id_choice
            for id_choice, choice in self.client.get(url)
            .context["form"]
            .fields["parser"]
            .choices
        }
        response_fake = self.client.post(
            url,
            {
                "upload-file": "Upload",
                "with-file-parser": choices["Cities"],
                "with-file-file": fake_archive,
                "with-file-encoding": "UTF-8",
            },
        )
        self.assertEqual(response_fake.status_code, 200)
        self.assertEqual(mocked.call_count, 1)

        Parser.label = None

    def test_import_form_no_parser_no_superuser(self):
        self.client.force_login(user=self.super_user)

        real_archive = open("geotrek/common/tests/data/test.zip", "rb+")
        url = reverse("common:import_dataset")

        response_real = self.client.post(
            url,
            {
                "upload-file": "Upload",
                "with-file-parser": "1",
                "with-file-file": real_archive,
                "with-file-encoding": "UTF-8",
            },
        )
        self.assertEqual(response_real.status_code, 200)
        self.assertContains(response_real, '<form method="post"')

    def test_import_from_web_bad_parser(self):
        self.client.force_login(user=self.super_user)

        url = reverse("common:import_dataset")

        response_real = self.client.post(
            url,
            {
                "import-web": "Upload",
                "without-file-parser": "9999999",
            },
        )
        self.assertEqual(response_real.status_code, 200)
        self.assertContains(
            response_real,
            "Select a valid choice. 9999999 is not one of the available choices.",
        )
        # There is no parser available for user not superuser

    def test_import_from_web_good_parser(self):
        self.client.force_login(user=self.super_user)

        url = reverse("common:import_dataset")
        real_key = (
            self.client.get(url)
            .context["form_without_file"]
            .fields["parser"]
            .choices[0][0]
        )
        response_real = self.client.post(
            url,
            {
                "import-web": "Upload",
                "without-file-parser": real_key,
            },
        )
        self.assertEqual(response_real.status_code, 200)
        self.assertNotContains(
            response_real,
            f"Select a valid choice. {real_key} is not one of the available choices.",
        )


class HDViewPointViewTest(TestCase):
    def setUp(self):
        ContentType.objects.clear_cache()

    @classmethod
    def setUpTestData(cls):
        # Create objects
        cls.trek = TrekFactory(published=False)
        cls.license = LicenseFactory()
        # Create user with proper permissions
        cls.user_perm = UserFactory.create()
        add_perm = Permission.objects.get(codename="add_hdviewpoint")
        read_perm = Permission.objects.get(codename="read_hdviewpoint")
        update_perm = Permission.objects.get(codename="change_hdviewpoint")
        delete_perm = Permission.objects.get(codename="delete_hdviewpoint")
        cls.user_perm.user_permissions.add(
            add_perm, read_perm, update_perm, delete_perm
        )
        # Prepare access to test image
        cls.directory = os.path.join(
            os.path.dirname(os.path.realpath(__file__)), "data"
        )
        cls.files = [f for f in os.listdir(cls.directory)]

    def test_crud_view(self):
        """
        Test CRUD rights and views for HD View Point object
        """
        self.client.force_login(user=self.user_perm)
        # Test create view
        response = self.client.get(
            f"{HDViewPoint.get_add_url()}?object_id={self.trek.pk}&content_type={ContentType.objects.get_for_model(Trek).pk}"
        )
        self.assertEqual(response.status_code, 200)
        img = get_dummy_uploaded_image()
        data = {
            "picture": img,
            "title_en": "Un titre",
            "author": "Someone",
            "legend_en": "Something",
            "geom": "SRID=2154;POINT(0 0)",
            "license": self.license.pk,
        }
        response = self.client.post(
            f"{HDViewPoint.get_add_url()}?object_id={self.trek.pk}&content_type={ContentType.objects.get_for_model(Trek).pk}",
            data,
        )
        vp = HDViewPoint.objects.first()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.trek, vp.content_object)
        self.assertIn("dummy_img", vp.picture.name)
        self.assertEqual(vp.title, "Un titre")
        self.assertEqual(vp.author, "Someone")
        self.assertEqual(vp.legend, "Something")
        self.assertEqual(vp.license, self.license)
        self.assertEqual(vp.geom, Point((0, 0), srid=2154))
        # TODO assert annotations

        # Test Update view
        response = self.client.get(vp.get_update_url())
        self.assertEqual(response.status_code, 200)
        img = get_dummy_uploaded_image()
        data = {
            "picture": img,
            "title_en": "Un titre",
            "author_en": "Someone",
            "legend_en": "Something else",
            "geom": "SRID=2154;POINT(0 0)",
        }
        response = self.client.post(vp.get_update_url(), data)
        self.assertRedirects(
            response,
            f"/hdviewpoint/{vp.pk}/",
            status_code=302,
            target_status_code=200,
            msg_prefix="",
            fetch_redirect_response=True,
        )
        vp = HDViewPoint.objects.first()
        self.assertEqual(vp.legend, "Something else")
        self.assertEqual(vp.license, None)

        # Test detail view
        response = self.client.get(vp.get_detail_url())
        self.assertIn(b"Un titre", response.content)

        # Test delete view
        vp = HDViewPoint.objects.first()
        response = self.client.post(vp.get_delete_url(), {}, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(HDViewPoint.objects.count(), 0)

    def test_tiles_view(self):
        """
        Test access rights for HD View Point tile endpoint
        """
        # Create HD View point with a dummy image
        self.path = os.path.join(self.directory, "empty_image.jpg")
        self.assertEqual(os.path.getsize(self.path), 18438)
        viewpoint = HDViewPointFactory.create(
            object_id=self.trek.pk, content_type=ContentType.objects.get_for_model(Trek)
        )
        with open(self.path, "rb") as picto_file:
            viewpoint.picture = File(picto_file, name="empty_image.jpg")
            viewpoint.save()

        # Test unlogged user cannot access HD View Point tiles
        tile_url = viewpoint.get_picture_tile_url(x=0, y=0, z=0)
        response = self.client.get(tile_url)
        self.assertEqual(response.status_code, 403)

        # Test unlogged user can access HD View Point tiles if related trek is published
        self.trek.published = True
        self.trek.save()
        response = self.client.get(tile_url)
        self.assertEqual(response.status_code, 200)
        self.trek.published = False  # Revert to previous state
        self.trek.save()

        # Test logged in user can access HD View Point tiles
        self.client.force_login(user=self.user_perm)
        response = self.client.get(tile_url)
        self.assertEqual(response.status_code, 200)

    def test_annotate_view(self):
        """
        Test annotations form view contains form and title
        """
        self.client.force_login(user=self.user_perm)
        vp = HDViewPointFactory(content_object=self.trek)
        response = self.client.get(vp.get_annotate_url())
        self.assertEqual(response.status_code, 200)
        self.assertIsInstance(response.context["form"], HDViewPointAnnotationForm)

    def test_viewset(self):
        self.client.force_login(user=self.user_perm)
        vp = HDViewPointFactory(content_object=self.trek)
        response = self.client.get(
            reverse(
                "common:hdviewpoint-drf-detail",
                kwargs={"pk": vp.pk, "format": "geojson"},
            )
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("id", response.json().get("properties"))
        self.assertIn("title", response.json().get("properties"))

    def test_vector_tiles(self):
        self.client.force_login(user=self.user_perm)
        vp = HDViewPointFactory(content_object=self.trek)
        geom_transformed = vp.geom.transform(4326, clone=True)
        tile = mercantile.tile(geom_transformed.x, geom_transformed.y, 10)
        mvt_url = reverse(
            "common:hdviewpoint-drf-mvt",
            kwargs={"z": tile.z, "x": tile.x, "y": tile.y},
        )
        response = self.client.get(mvt_url)
        self.assertEqual(response.status_code, 200)
        self.assertGreater(len(response.content), 0)

        empty_mvt_url = reverse(
            "common:hdviewpoint-drf-mvt", kwargs={"z": 10, "x": 0, "y": 0}
        )
        empty_response = self.client.get(empty_mvt_url)
        self.assertEqual(empty_response.status_code, 204)
        self.assertEqual(empty_response.content, b"")

        invalid_mvt_url = reverse(
            "common:hdviewpoint-drf-mvt", kwargs={"z": 2, "x": 99, "y": 0}
        )
        invalid_response = self.client.get(invalid_mvt_url)
        self.assertEqual(invalid_response.status_code, 400)

        tilejson_url = reverse("common:hdviewpoint-drf-tilejson")
        tilejson_response = self.client.get(tilejson_url)
        self.assertEqual(tilejson_response.status_code, 200)
        tilejson = tilejson_response.json()
        self.assertEqual(tilejson["vector_layers"][0]["fields"], {"title": "String"})


class ConfigViewTest(AuthentFixturesMixin, TestCase):
    HIDDEN_FIELDS = {
        "signage": ["access", "code"],
        "infrastructure": ["conditions"],
        "intervention": ["end_date"],
        "report": ["problem_magnitude"],
        "attachment": ["legend"],
    }

    @classmethod
    def setUpTestData(cls):
        cls.superuser = SuperUserFactory.create(password="password")
        UserProfileFactory.create(user=cls.superuser)
        cls.user = UserFactory.create(password="password")
        UserProfileFactory.create(user=cls.user)

        Permission.objects.get_or_create(
            codename="change_geom_signage",
            content_type=ContentType.objects.get_for_model(Signage),
        )
        perm_change_geom_infrastructure, _ = Permission.objects.get_or_create(
            codename="change_geom_infrastructure",
            content_type=ContentType.objects.get_for_model(Infrastructure),
        )
        Permission.objects.get_or_create(
            codename="change_geom_intervention",
            content_type=ContentType.objects.get_for_model(Intervention),
        )
        Permission.objects.get_or_create(
            codename="change_geom_report",
            content_type=ContentType.objects.get_for_model(Report),
        )
        perm_add_signage = Permission.objects.get(codename="add_signage")
        perm_delete_intervention = Permission.objects.get(
            codename="delete_intervention"
        )
        perm_view_report = Permission.objects.get(codename="read_report")
        cls.user.user_permissions.add(perm_add_signage)
        cls.user.user_permissions.add(perm_change_geom_infrastructure)
        cls.user.user_permissions.add(perm_delete_intervention)
        cls.user.user_permissions.add(perm_view_report)

    def authenticate(self, user):
        r = self.client.post(
            reverse("common:token_obtain_pair"),
            data={"username": user.username, "password": "password"},
        )
        data = r.json()
        return f"Bearer {data['access']}"

    def get_permissions(self):
        data = {
            "signage": {
                "create": True,
                "update_geom": False,
                "update": False,
                "delete": False,
                "read": False,
            },
            "infrastructure": {
                "create": False,
                "update_geom": True,
                "update": False,
                "delete": False,
                "read": False,
            },
            "intervention": {
                "create": False,
                "update_geom": False,
                "update": False,
                "delete": True,
                "read": False,
            },
            "report": {
                "create": False,
                "update_geom": False,
                "update": False,
                "delete": False,
                "read": True,
            },
            "attachment": {
                "create": False,
                "update": False,
                "delete": False,
                "read": False,
            },
            "is_superuser": False,
            "can_bypass_structure": False,
        }
        return data

    def test_wrong_user_authentification(self):
        token = "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIiwiYWRtaW4iOnRydWUsImlhdCI6MTUxNjIzOTAyMn0.KMUFsIDTnFmyG3nMiGM6H9FNFUROf3wh7SmqJp-QV30"
        r = self.client.get(
            reverse("common:gtam_config"), headers={"Authorization": token}
        )
        data = r.json()
        self.assertEqual(data["code"], "token_not_valid")

    def test_IntervalSyncData(self):
        token = self.authenticate(self.superuser)
        r = self.client.get(
            reverse("common:gtam_config"), headers={"Authorization": token}
        )

        data = r.json()
        self.assertEqual(
            data["settings"]["intervalSyncInHours"]["data"],
            settings.GTAM_CONFIG["DATA_INTERVAL_SYNC"],
        )
        self.assertEqual(
            data["settings"]["intervalSyncInHours"]["references"],
            settings.GTAM_CONFIG["REFERENCES_INTERVAL_SYNC"],
        )

    def test_map(self):
        token = self.authenticate(self.superuser)
        r = self.client.get(
            reverse("common:gtam_config"), headers={"Authorization": token}
        )

        data = r.json()
        self.assertEqual(
            list(data["settings"]["map"]["layers"].keys()), ["online", "offline"]
        )
        self.assertEqual(
            data["settings"]["map"]["localOptions"]["bounds"],
            list(
                api_bbox(
                    settings.SPATIAL_EXTENT, settings.SRID, settings.VIEWPORT_MARGIN
                )
            ),
        )

    def test_appOptions(self):
        token = self.authenticate(self.superuser)
        r = self.client.get(
            reverse("common:gtam_config"), headers={"Authorization": token}
        )

        data = r.json()
        self.assertEqual(
            data["settings"]["appOptions"]["minZoom"],
            settings.GTAM_CONFIG["SYNC_MAP_MIN_ZOOM"],
        )

    def test_user_response(self):
        token = self.authenticate(self.user)
        r = self.client.get(
            reverse("common:gtam_config"), headers={"Authorization": token}
        )

        data = r.json()
        self.assertEqual(
            data["user"]["attachedStructure"]["id"], self.user.userprofile.structure_id
        )
        self.assertEqual(
            data["user"]["attachedStructure"]["label"],
            self.user.userprofile.structure.name,
        )
        self.assertEqual(data["user"]["email"], self.user.email)
        self.assertEqual(data["user"]["firstName"], self.user.first_name)
        self.assertEqual(data["user"]["lastName"], self.user.last_name)
        self.assertEqual(data["user"]["userName"], self.user.username)
        self.assertEqual(data["user"]["permissions"], self.get_permissions())

    @override_settings(HIDDEN_FORM_FIELDS=HIDDEN_FIELDS)
    def test_forms_response(self):
        token = self.authenticate(self.user)
        r = self.client.get(
            reverse("common:gtam_config"), headers={"Authorization": token}
        )

        data = r.json()

        hidden_fields = self.HIDDEN_FIELDS
        hidden_fields.pop("attachment")
        self.assertEqual(data["forms"]["hiddenFields"], hidden_fields)


class CommonReferencesTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user_structure = StructureFactory.create()
        cls.structure = StructureFactory.create()
        cls.user_structure_organism = OrganismFactory.create(
            structure=cls.user_structure
        )
        cls.other_structure_organism = OrganismFactory.create(structure=cls.structure)
        cls.organism = OrganismFactory.create()
        cls.access_mean = AccessMeanFactory.create()

        cls.superuser = SuperUserFactory.create(password="password")
        UserProfileFactory(user=cls.superuser, structure=cls.user_structure)

        cls.user = UserFactory.create(password="password")
        UserProfileFactory(user=cls.user, structure=cls.user_structure)

    def authenticate(self, user):
        r = self.client.post(
            reverse("common:token_obtain_pair"),
            data={"username": user.username, "password": "password"},
        )
        data = r.json()
        return f"Bearer {data['access']}"

    def test_data_as_user(self):
        token = self.authenticate(self.user)
        r = self.client.get(
            reverse("common:common_references"), headers={"Authorization": token}
        )
        data = r.json()

        self.assertEqual(len(data["structure"]), Structure.objects.all().count() - 1)
        self.assertEqual(len(data["organism"]), Organism.objects.all().count() - 1)
        self.assertEqual(len(data["accessmean"]), AccessMean.objects.all().count())
        self.assertEqual(
            data["structure"],
            [{"id": self.user_structure.id, "name": self.user_structure.name}],
        )
        self.assertCountEqual(
            data["organism"],
            [
                {
                    "id": self.user_structure_organism.id,
                    "name": self.user_structure_organism.organism,
                },
                {"id": self.organism.id, "name": self.organism.organism},
            ],
        )
        self.assertEqual(
            data["accessmean"],
            [{"id": self.access_mean.id, "name": self.access_mean.label}],
        )

    def test_data_as_superuser(self):
        token = self.authenticate(self.superuser)
        r = self.client.get(
            reverse("common:common_references"), headers={"Authorization": token}
        )
        data = r.json()

        self.assertEqual(len(data["structure"]), Structure.objects.all().count())
        self.assertEqual(len(data["organism"]), Organism.objects.all().count())
        self.assertEqual(len(data["accessmean"]), AccessMean.objects.all().count())
        self.assertCountEqual(
            data["structure"],
            [
                {"id": self.user_structure.id, "name": self.user_structure.name},
                {"id": self.structure.id, "name": self.structure.name},
            ],
        )
        self.assertCountEqual(
            data["organism"],
            [
                {"id": self.organism.id, "name": self.organism.organism},
                {
                    "id": self.user_structure_organism.id,
                    "name": self.user_structure_organism.organism,
                },
                {
                    "id": self.other_structure_organism.id,
                    "name": self.other_structure_organism.organism,
                },
            ],
        )
        self.assertEqual(
            data["accessmean"][0],
            {"id": self.access_mean.id, "name": self.access_mean.label},
        )


class GeotrekVectorTilesTest(TestCase):
    def setUp(self):
        self.user = SuperUserFactory.create()
        self.client.force_login(user=self.user)

    def test_soft_deleted_objects_excluded_from_mvt(self):
        trek = TrekFactory.create()
        centroid = trek.geom.centroid.transform(4326, clone=True)
        tile = mercantile.tile(centroid.x, centroid.y, 10)
        mvt_url = reverse(
            "trekking:trek-drf-mvt",
            kwargs={"z": tile.z, "x": tile.x, "y": tile.y},
        )

        response = self.client.get(mvt_url)
        self.assertEqual(response.status_code, 200)
        self.assertGreater(len(response.content), 0)

        trek.delete()
        response_after_delete = self.client.get(mvt_url)
        self.assertEqual(response_after_delete.status_code, 204)
        self.assertEqual(response_after_delete.content, b"")

    def test_point_topology_viewsets_disable_simplification(self):
        from geotrek.signage.views import BladeViewSet, SignageViewSet
        from geotrek.trekking.views import POIViewSet, ServiceViewSet

        for viewset_cls in (POIViewSet, ServiceViewSet, SignageViewSet, BladeViewSet):
            layer = viewset_cls().get_layers()[0]
            self.assertEqual(layer.get_id_field(), "id")
            self.assertIsNone(layer.get_simplify_tolerance(6))

    def test_geometry_collection_mvt_with_simplification(self):
        from geotrek.outdoor.tests.factories import SiteFactory

        site = SiteFactory.create()
        centroid = site.geom.centroid.transform(4326, clone=True)
        for zoom in (10, 12):
            tile = mercantile.tile(centroid.x, centroid.y, zoom)
            mvt_url = reverse(
                "outdoor:site-drf-mvt",
                kwargs={"z": tile.z, "x": tile.x, "y": tile.y},
            )
            response = self.client.get(mvt_url)
            self.assertEqual(response.status_code, 200)
            self.assertGreater(len(response.content), 0)
