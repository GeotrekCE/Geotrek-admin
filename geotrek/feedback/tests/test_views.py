import csv
import json
import re
from io import StringIO
from unittest import mock

from django.conf import settings
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.contrib.gis.geos import Point
from django.core import mail
from django.test import TestCase
from django.test.utils import override_settings
from django.utils.module_loading import import_string
from freezegun import freeze_time
from mapentity.tests.factories import SuperUserFactory, UserFactory
from rest_framework.reverse import reverse

from geotrek.authent.tests.base import AuthentFixturesMixin
from geotrek.feedback import models as feedback_models
from geotrek.maintenance.tests.factories import (
    InfrastructureInterventionFactory,
    ReportInterventionFactory,
)
from geotrek.zoning.models import City

from ...authent.tests.factories import UserProfileFactory
from ...common.tests import CommonTest
from ...common.tests.mixins import AttachmentTestMixin
from ..models import (
    Report,
    ReportActivity,
    ReportCategory,
    ReportProblemMagnitude,
    ReportStatus,
)
from . import factories as feedback_factories
from .factories import (
    ReportActivityFactory,
    ReportCategoryFactory,
    ReportFactory,
    ReportProblemMagnitudeFactory,
    ReportStatusFactory,
)
from .test_suricate_sync import (
    SURICATE_REPORT_SETTINGS,
    test_for_all_suricate_modes,
    test_for_report_and_basic_modes,
    test_for_workflow_mode,
)


class ReportViewsetMailSend(TestCase):
    @override_settings(SURICATE_REPORT_SETTINGS=SURICATE_REPORT_SETTINGS)
    @override_settings(SURICATE_REPORT_ENABLED=True)
    @override_settings(SURICATE_MANAGEMENTT_ENABLED=False)
    @mock.patch("geotrek.feedback.helpers.requests.post")
    def test_mail_send_on_request(self, mocked_post):
        mock_response = mock.Mock()
        mock_response.content = json.dumps({"code_ok": "true"}).encode()
        mock_response.status_code = 200
        mocked_post.return_value = mock_response
        response = self.client.post(
            "/api/en/reports/report",
            {
                "geom": '{"type":"Point","coordinates":[4.3728446995373815,43.856935212211454]}',
                "email": "test_post@geotrek.local",
                "comment": "Test comment <>",
                "activity": feedback_factories.ReportActivityFactory.create().pk,
                "problem_magnitude": feedback_factories.ReportProblemMagnitudeFactory.create().pk,
            },
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(mail.outbox[-1].subject, "Geotrek : Signal a mistake")
        self.assertIn("We acknowledge receipt of your feedback", mail.outbox[-1].body)
        self.assertEqual(mail.outbox[-1].from_email, settings.DEFAULT_FROM_EMAIL)
        created_report = feedback_models.Report.objects.filter(
            email="test_post@geotrek.local"
        ).first()
        self.assertEqual(created_report.comment, "Test comment &lt;&gt;")


class ReportSerializationOptimizeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = SuperUserFactory.create()
        cls.classified_status = feedback_factories.ReportStatusFactory(
            identifier="classified", label="Classé sans suite"
        )
        cls.filed_status = feedback_factories.ReportStatusFactory(
            identifier="filed", label="Classé sans suite"
        )
        cls.classified_report_1 = feedback_factories.ReportFactory(
            status=cls.classified_status
        )
        cls.classified_report_2 = feedback_factories.ReportFactory(
            status=cls.classified_status
        )
        cls.classified_report_3 = feedback_factories.ReportFactory(
            status=cls.classified_status
        )
        cls.filed_report = feedback_factories.ReportFactory(status=cls.filed_status)

    def setUp(cls):
        cls.client.force_login(cls.user)

    @test_for_workflow_mode
    def test_report_layer_cache(self):
        """Checks report's cache"""
        # There are 4 queries to get layer
        with self.assertNumQueries(4):
            response = self.client.get(
                reverse("feedback:report-drf-list", format="geojson")
            )
        self.assertEqual(len(response.json()["features"]), 4)

        # We have 1 less query because the generation of report was cached
        with self.assertNumQueries(3):
            self.client.get(reverse("feedback:report-drf-list", format="geojson"))

        self.classified_report_4 = feedback_factories.ReportFactory(
            status=self.classified_status
        )
        # Bypass workflow's save method does not actually save
        self.classified_report_4.save_no_suricate()

        # Cache is updated when we add a report
        with self.assertNumQueries(4):
            self.client.get(reverse("feedback:report-drf-list", format="geojson"))

        self.filed_report = feedback_factories.ReportFactory(status=self.filed_status)


class ReportViewsTest(AttachmentTestMixin, CommonTest):
    model = feedback_models.Report
    modelfactory = feedback_factories.ReportFactory
    userfactory = SuperUserFactory
    expected_json_geom = {
        "type": "Point",
        "coordinates": [3.0, 46.5],
    }
    extra_column_list = ["comment", "advice"]

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        feedback_factories.WorkflowManagerFactory(user=UserFactory())

    def get_expected_geojson_geom(self):
        return self.expected_json_geom

    def get_expected_geojson_attrs(self):
        return {
            "id": self.obj.pk,
            "color": self.obj.status.color,
            "name": str(self.obj),
        }

    def get_expected_datatables_attrs(self):
        return {
            "activity": self.obj.activity.label,
            "category": self.obj.category.label,
            "date_update": "17/03/2020 00:00:00",
            "id": self.obj.pk,
            "status": str(self.obj.status),
            "eid": f'<a data-pk="{self.obj.pk}" href="/report/{self.obj.pk}/" title="Report {self.obj.pk}">Report {self.obj.pk}</a>',
        }

    def get_bad_data(self):
        return {"geom": "FOO"}, "Invalid geometry value."

    def get_good_data(self):
        return {
            "geom": '{"type": "Point", "coordinates": [0, 0]}',
            "email": "yeah@you.com",
            "activity": feedback_factories.ReportActivityFactory.create().pk,
            "problem_magnitude": feedback_factories.ReportProblemMagnitudeFactory.create().pk,
        }

    def get_expected_popup_content(self):
        return (
            f'<div class="d-flex flex-column justify-content-center">\n'
            f'    <p class="text-center m-0 p-1"><strong>{str(self.obj)}</strong></p>\n    \n'
            f'        <p class="m-0 p-1">\n'
            f"            {str(self.obj.category)}<br>\n"
            f"        </p>\n    \n"
            f'    <a id="detail-btn" href="/report/{self.obj.pk}/" class="btn btn-sm btn-info mt-2">Detail sheet</a>\n'
            f"</div>"
        )

    def test_good_data_with_name(self):
        """Test report created if `name` in data"""
        data = self.get_good_data()
        data["name"] = "Anonymous"
        response = self.client.post(self._get_add_url(), data)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(re.match(r"/report/[0-9]*/", response.url))
        obj = self.model.objects.last()
        self.assertEqual(obj.email, data["email"])
        self.logout()

    def test_crud_status(self):
        if self.model is None:
            return  # Abstract test should not run

        obj = self.modelfactory()

        response = self.client.get(obj.get_list_url())
        self.assertEqual(response.status_code, 200)

        response = self.client.get(
            obj.get_detail_url().replace(str(obj.pk), "1234567890")
        )
        self.assertEqual(response.status_code, 404)

        response = self.client.get(obj.get_detail_url())
        self.assertEqual(response.status_code, 200)

        response = self.client.get(obj.get_update_url())
        self.assertEqual(response.status_code, 200)
        self._post_update_form(obj)

        response = self.client.get(obj.get_delete_url())
        self.assertEqual(response.status_code, 200)

        url = obj.get_detail_url()
        obj.delete()
        response = self.client.get(url)
        # No delete mixin
        self.assertEqual(response.status_code, 200)

        self._post_add_form()

        # Test to update without login
        self.logout()

        obj = self.modelfactory()

        response = self.client.get(self.model.get_add_url())
        self.assertEqual(response.status_code, 302)
        response = self.client.get(obj.get_update_url())
        self.assertEqual(response.status_code, 302)

    @test_for_all_suricate_modes
    def test_custom_columns_mixin_on_list(self):
        # Assert columns equal mandatory columns plus custom extra columns
        if self.model is None:
            return
        with override_settings(COLUMNS_LISTS={"feedback_view": self.extra_column_list}):
            self.assertEqual(
                import_string(
                    f"geotrek.{self.model._meta.app_label}.views.{self.model.__name__}List"
                )().columns,
                ["id", "eid", "activity", "comment", "advice"],
            )

    @test_for_all_suricate_modes
    def test_custom_columns_mixin_on_export(self):
        # Assert columns equal mandatory columns plus custom extra columns
        if self.model is None:
            return
        with override_settings(
            COLUMNS_LISTS={"feedback_export": self.extra_column_list}
        ):
            self.assertEqual(
                import_string(
                    f"geotrek.{self.model._meta.app_label}.views.{self.model.__name__}FormatList"
                )().columns,
                ["id", "email", "comment", "advice"],
            )

    @test_for_all_suricate_modes
    def test_coordinates_in_export(self):
        "Check X and Y coordinates in CSV exports"

        x, y = 830872.1630, 6310365.1393
        self.modelfactory(geom=Point(x, y, srid=2154))
        response = self.client.get("/report/list/export/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get("Content-Type"), "text/csv")
        reader = csv.DictReader(
            StringIO(response.content.decode("utf-8")), delimiter=","
        )
        dict_from_csv = dict(next(iter(reader)))
        column_names = list(dict_from_csv.keys())
        self.assertIn("Coord_X", column_names)
        self.assertIn("Coord_Y", column_names)
        self.assertAlmostEqual(float(dict_from_csv["Coord_X"]), 4.62, 1)
        self.assertAlmostEqual(float(dict_from_csv["Coord_Y"]), 43.88, 1)

    @test_for_all_suricate_modes
    def test_cities_in_export(self):
        "Check cities in CSV exports"

        self.modelfactory(geom=Point(5, 5, srid=2154))
        city, created = City.objects.get_or_create(
            code="30100",
            name="Alès",
            geom="SRID=2154;MULTIPOLYGON(((0 0, 0 10, 10 10, 10 0, 0 0)))",
        )
        response = self.client.get("/report/list/export/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get("Content-Type"), "text/csv")
        reader = csv.DictReader(
            StringIO(response.content.decode("utf-8")), delimiter=","
        )
        dict_from_csv = dict(next(iter(reader)))
        column_names = list(dict_from_csv.keys())
        self.assertIn("Cities", column_names)
        self.assertEqual(dict_from_csv["Cities"], city.name)

    @freeze_time("2020-03-17")
    def test_api_datatables_list_for_model_in_suricate_mode(self):
        self.report = feedback_factories.ReportFactory()
        with override_settings(SURICATE_WORKFLOW_ENABLED=True):
            list_url = f"/api/{self.model._meta.model_name}/drf/{self.model._meta.model_name}s.datatables"
            response = self.client.get(list_url)
            self.assertEqual(response.status_code, 200, f"{list_url} not found")
            content_json = response.json()
            datatable_attrs = {
                "activity": self.report.activity.label,
                "category": self.report.category.label,
                "date_update": "17/03/2020 00:00:00",
                "id": self.report.pk,
                "status": str(self.report.status),
                "eid": f'<a data-pk="{self.report.pk}" href="/report/{self.report.pk}/" title="Report {self.report.eid}">Report {self.report.eid}</a>',
            }
            self.assertEqual(
                content_json,
                {
                    "data": [datatable_attrs],
                    "draw": 1,
                    "recordsFiltered": 1,
                    "recordsTotal": 1,
                },
            )

    @test_for_workflow_mode
    def test_creation_redirects_to_list_view(self):
        data = {
            "geom": '{"type": "Point", "coordinates": [0, 0]}',
            "email": "yeah@you.com",
            "activity": feedback_factories.ReportActivityFactory.create().pk,
            "problem_magnitude": feedback_factories.ReportProblemMagnitudeFactory.create().pk,
            "category": feedback_factories.ReportCategoryFactory.create().pk,
            "comment": "a comment",
        }
        response = self.client.post(self.model.get_add_url(), data)
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, expected_url=reverse("feedback:report_list"))

    def test_add_attachment(self):
        target = ReportFactory.create()
        content_type = ContentType.objects.get_for_model(target)
        self.validate_attachment_creation(
            "feedback:report-drf-add-attachment", target, content_type
        )


class SuricateViewPermissions(AuthentFixturesMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.workflow_manager_user = UserFactory()
        cls.normal_user = UserFactory()
        cls.super_user = SuperUserFactory()
        cls.classified_status = feedback_factories.ReportStatusFactory(
            identifier="classified"
        )
        cls.solved_intervention_status = feedback_factories.ReportStatusFactory(
            identifier="solved_intervention"
        )
        cls.solved_status = feedback_factories.ReportStatusFactory(identifier="solved")
        feedback_factories.WorkflowManagerFactory(user=cls.workflow_manager_user)
        cls.admin = SuperUserFactory(username="Admin", password="drowssap")
        feedback_factories.ReportFactory(
            current_user=cls.normal_user,
            assigned_handler=cls.normal_user,
            status=cls.classified_status,
        )
        feedback_factories.ReportFactory(
            current_user=cls.normal_user,
            assigned_handler=cls.normal_user,
            status=cls.solved_intervention_status,
        )
        feedback_factories.ReportFactory(
            current_user=cls.normal_user,
            assigned_handler=cls.normal_user,
            status=cls.solved_status,
        )
        feedback_factories.ReportFactory(
            current_user=cls.workflow_manager_user, status=cls.classified_status
        )
        feedback_factories.ReportFactory(status=cls.classified_status)
        permission = Permission.objects.get(name__contains="Can read Report")
        permission_export = Permission.objects.get(name__contains="Can export Report")
        cls.workflow_manager_user.user_permissions.add(permission)
        cls.workflow_manager_user.user_permissions.add(permission_export)
        cls.normal_user.user_permissions.add(permission)
        cls.normal_user.user_permissions.add(permission_export)
        cls.intervention = ReportInterventionFactory()
        cls.unrelated_intervention = InfrastructureInterventionFactory()

    @test_for_workflow_mode
    def test_manager_sees_everything(self):
        self.client.force_login(user=self.workflow_manager_user)
        response = self.client.get(reverse("feedback:report_list"), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context_data["object_list"].count(), 6)
        response = self.client.get(
            reverse("feedback:report-drf-list", format="geojson"),
            data={"status": self.classified_status.pk},
        )
        self.assertEqual(len(response.json()["features"]), 3)
        response = self.client.get(
            reverse("feedback:report-drf-list", format="geojson"),
            data={"status": self.solved_intervention_status.pk},
        )
        self.assertEqual(len(response.json()["features"]), 1)
        response = self.client.get(
            reverse("feedback:report-drf-list", format="geojson"),
            data={"status": self.solved_status.pk},
        )
        self.assertEqual(len(response.json()["features"]), 1)

    @test_for_workflow_mode
    def test_normal_user_sees_only_assigned_reports(self):
        self.client.force_login(user=self.normal_user)
        response = self.client.get(reverse("feedback:report_list"), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context_data["object_list"].count(), 3)
        response = self.client.get(
            reverse("feedback:report-drf-list", format="geojson"),
            data={"status": self.classified_status.pk},
        )
        self.assertEqual(len(response.json()["features"]), 1)
        response = self.client.get(
            reverse("feedback:report-drf-list", format="geojson"),
            data={"status": self.solved_intervention_status.pk},
        )
        self.assertEqual(len(response.json()["features"]), 1)
        response = self.client.get(
            reverse("feedback:report-drf-list", format="geojson"),
            data={"status": self.solved_status.pk},
        )
        self.assertEqual(len(response.json()["features"]), 1)

    @test_for_workflow_mode
    def test_normal_user_mvt_filters_by_assigned_handler(self):
        import uuid

        import mercantile
        from django.contrib.gis.geos import Point

        unassigned_report = feedback_factories.ReportFactory(
            external_uuid=uuid.uuid4(),
            geom=Point(900000, 6500000, srid=settings.SRID),
            status=self.classified_status,
        )
        pt = unassigned_report.geom.transform(4326, clone=True)
        tile = mercantile.tile(pt.x, pt.y, 12)
        mvt_url = reverse(
            "feedback:report-drf-mvt",
            kwargs={"z": tile.z, "x": tile.x, "y": tile.y},
        )

        self.client.force_login(user=self.workflow_manager_user)
        manager_response = self.client.get(mvt_url)
        self.assertEqual(manager_response.status_code, 200)
        self.assertGreater(len(manager_response.content), 0)

        self.client.force_login(user=self.normal_user)
        normal_response = self.client.get(mvt_url)
        self.assertEqual(normal_response.status_code, 204)

        tilejson_response = self.client.get(reverse("feedback:report-drf-tilejson"))
        self.assertEqual(tilejson_response.status_code, 200)
        self.assertEqual(tilejson_response.json()["vector_layers"][0]["fields"], {})

    @test_for_workflow_mode
    def test_super_user_sees_everything(self):
        self.client.force_login(user=self.super_user)
        response = self.client.get(reverse("feedback:report_list"), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context_data["object_list"].count(), 6)
        response = self.client.get(
            reverse("feedback:report-drf-list", format="geojson"),
            data={"status": self.classified_status.pk},
        )
        self.assertEqual(len(response.json()["features"]), 3)
        response = self.client.get(
            reverse("feedback:report-drf-list", format="geojson"),
            data={"status": self.solved_intervention_status.pk},
        )
        self.assertEqual(len(response.json()["features"]), 1)
        response = self.client.get(
            reverse("feedback:report-drf-list", format="geojson"),
            data={"status": self.solved_status.pk},
        )
        self.assertEqual(len(response.json()["features"]), 1)

    @test_for_report_and_basic_modes
    def test_normal_user_sees_everything_1(self):
        self.client.force_login(user=self.normal_user)
        response = self.client.get(reverse("feedback:report_list"), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context_data["object_list"].count(), 6)
        response = self.client.get(
            reverse("feedback:report-drf-list", format="geojson"),
            data={"status": self.classified_status.pk},
        )
        self.assertEqual(len(response.json()["features"]), 3)
        response = self.client.get(
            reverse("feedback:report-drf-list", format="geojson"),
            data={"status": self.solved_intervention_status.pk},
        )
        self.assertEqual(len(response.json()["features"]), 1)
        response = self.client.get(
            reverse("feedback:report-drf-list", format="geojson"),
            data={"status": self.solved_status.pk},
        )
        self.assertEqual(len(response.json()["features"]), 1)

    @test_for_workflow_mode
    def test_cannot_delete_report_intervention(self):
        self.client.force_login(user=self.admin)
        response = self.client.get(
            f"/intervention/edit/{self.intervention.pk}/", follow=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("disabled delete", response.content.decode("utf-8"))

    @test_for_workflow_mode
    def test_can_delete_closed_report_intervention(self):
        self.client.force_login(user=self.admin)
        report = self.intervention.target
        report.status = self.solved_status
        report.save()
        response = self.client.get(
            f"/intervention/edit/{self.intervention.pk}/", follow=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("delete", response.content.decode("utf-8"))
        self.assertNotIn("disabled delete", response.content.decode("utf-8"))

    @test_for_report_and_basic_modes
    def test_can_delete_report_intervention(self):
        self.client.force_login(user=self.admin)
        response = self.client.get(
            f"/intervention/edit/{self.intervention.pk}/", follow=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("delete", response.content.decode("utf-8"))
        self.assertNotIn("disabled delete", response.content.decode("utf-8"))

    @test_for_all_suricate_modes
    def test_can_delete_intervention(self):
        self.client.force_login(user=self.admin)
        response = self.client.get(
            f"/intervention/edit/{self.unrelated_intervention.pk}/", follow=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("delete", response.content.decode("utf-8"))
        self.assertNotIn("disabled delete", response.content.decode("utf-8"))

    @test_for_workflow_mode
    def test_csv_superuser_sees_emails(self):
        """Test CSV job costs export does contain emails for superuser"""
        self.client.force_login(user=self.super_user)
        response = self.client.get("/report/list/export/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get("Content-Type"), "text/csv")
        reader = csv.DictReader(
            StringIO(response.content.decode("utf-8")), delimiter=","
        )
        dict_from_csv = dict(next(iter(reader)))
        column_names = list(dict_from_csv.keys())
        self.assertIn("Email", column_names)

    @test_for_workflow_mode
    def test_csv_hidden_emails(self):
        """Test CSV job costs export do not contain emails for supervisor"""
        self.client.force_login(user=self.normal_user)
        response = self.client.get("/report/list/export/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get("Content-Type"), "text/csv")
        reader = csv.DictReader(
            StringIO(response.content.decode("utf-8")), delimiter=","
        )
        dict_from_csv = dict(next(iter(reader)))
        column_names = list(dict_from_csv.keys())
        self.assertNotIn("Email", column_names)

    @test_for_workflow_mode
    def test_csv_manager_sees_emails(self):
        """Test CSV job costs export does contain emails for manager"""
        self.client.force_login(user=self.workflow_manager_user)
        response = self.client.get("/report/list/export/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get("Content-Type"), "text/csv")
        reader = csv.DictReader(
            StringIO(response.content.decode("utf-8")), delimiter=","
        )
        dict_from_csv = dict(next(iter(reader)))
        column_names = list(dict_from_csv.keys())
        self.assertIn("Email", column_names)

    @test_for_workflow_mode
    def test_filters_manager_sees_emails(self):
        """Test list FilterSet does contain emails for manager"""
        self.client.force_login(user=self.workflow_manager_user)
        response = self.client.get("/report/filter/")
        self.assertContains(response, '<input type="text" name="email"')

    @test_for_workflow_mode
    def test_filters_hidden_emails(self):
        """Test list FilterSet do not contain emails for supervisor"""
        self.client.force_login(user=self.normal_user)
        response = self.client.get("/report/filter/")
        self.assertNotContains(response, '<input type="text" name="email"')

    @test_for_report_and_basic_modes
    def test_normal_filters_emails(self):
        """Test list FilterSet do contain emails for regular user"""
        self.client.force_login(user=self.normal_user)
        response = self.client.get("/report/filter/")
        self.assertContains(response, '<input type="text" name="email"')

    @test_for_report_and_basic_modes
    def test_normal_csv_emails(self):
        """Test CSV job costs export do contain emails for regular user"""
        self.client.force_login(user=self.normal_user)
        response = self.client.get("/report/list/export/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get("Content-Type"), "text/csv")
        reader = csv.DictReader(
            StringIO(response.content.decode("utf-8")), delimiter=","
        )
        dict_from_csv = dict(next(iter(reader)))
        column_names = list(dict_from_csv.keys())
        self.assertIn("Email", column_names)


class ReportReferencesTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.activity = ReportActivityFactory.create()
        cls.category = ReportCategoryFactory.create()
        cls.problem_magnitude = ReportProblemMagnitudeFactory.create()
        cls.status = ReportStatusFactory.create()
        cls.user = SuperUserFactory.create(password="password")
        UserProfileFactory(user=cls.user)

    def authenticate(self, user):
        r = self.client.post(
            reverse("common:token_obtain_pair"),
            data={"username": user.username, "password": "password"},
        )
        data = r.json()
        return f"Bearer {data['access']}"

    def test_data(self):
        token = self.authenticate(self.user)
        r = self.client.get(
            reverse("feedback:report_references"), headers={"Authorization": token}
        )
        data = r.json()

        self.assertEqual(
            len(data["reportactivity"]), ReportActivity.objects.all().count()
        )
        self.assertEqual(
            len(data["reportcategory"]), ReportCategory.objects.all().count()
        )
        self.assertEqual(
            len(data["reportproblemmagnitude"]),
            ReportProblemMagnitude.objects.all().count(),
        )
        self.assertEqual(len(data["reportstatus"]), ReportStatus.objects.all().count())
        self.assertEqual(
            data["reportactivity"][0],
            {"id": self.activity.id, "name": self.activity.label},
        )
        self.assertEqual(
            data["reportcategory"][0],
            {"id": self.category.id, "name": self.category.label},
        )
        self.assertEqual(
            data["reportproblemmagnitude"][0],
            {"id": self.problem_magnitude.id, "name": self.problem_magnitude.label},
        )
        self.assertEqual(
            data["reportstatus"][0], {"id": self.status.id, "name": self.status.label}
        )
        self.assertEqual(
            data["pictogram"], {"url": "http://testserver/static/images/report.png"}
        )


class ReportGTAMTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.report = ReportFactory.create()

        cls.activity = ReportActivityFactory.create()
        cls.category = ReportCategoryFactory.create()
        cls.problem_magnitude = ReportProblemMagnitudeFactory.create()
        cls.status = ReportStatusFactory.create()

        cls.user = SuperUserFactory.create(password="password")
        UserProfileFactory(user=cls.user)

    def authenticate(self, user):
        r = self.client.post(
            reverse("common:token_obtain_pair"),
            data={"username": user.username, "password": "password"},
        )
        data = r.json()
        return f"Bearer {data['access']}"

    def test_get(self):
        token = self.authenticate(self.user)
        list_url = "/api/report/drf/reports?format=gtam"
        response = self.client.get(list_url, headers={"Authorization": token})
        data = response.json()

        reports = [
            {
                "id": self.report.id,
                "date_insert": self.report.date_insert.isoformat().replace(
                    "+00:00", "Z"
                ),
                "date_update": self.report.date_update.isoformat().replace(
                    "+00:00", "Z"
                ),
                "email": self.report.email,
                "comment": self.report.comment,
                "geom": {"type": "Point", "coordinates": [3.0, 46.5]},
                "activity": {
                    "id": self.report.activity.id,
                    "name": self.report.activity.label,
                },
                "category": {
                    "id": self.report.category.id,
                    "name": self.report.category.label,
                },
                "problem_magnitude": {
                    "id": self.report.problem_magnitude.id,
                    "name": self.report.problem_magnitude.label,
                },
                "status": {
                    "id": self.report.status.id,
                    "name": self.report.status.label,
                },
            }
        ]

        self.assertEqual(data, reports)

    def _get_data(self):
        data = {
            "email": "toto@mail.com",
            "comment": "test comment",
            "geom": {"type": "Point", "coordinates": [4.0, 48.5]},
            "activity_id": self.activity.id,
            "category_id": self.category.id,
            "problem_magnitude_id": self.problem_magnitude.id,
            "status_id": self.status.id,
        }

        return json.dumps(data)

    def _check_data(self, report_id):
        report = Report.objects.get(pk=report_id)
        self.assertEqual(report.email, "toto@mail.com")
        self.assertEqual(report.comment, "test comment")
        self.assertEqual(report.activity, self.activity)
        self.assertEqual(report.category, self.category)
        self.assertEqual(report.problem_magnitude, self.problem_magnitude)
        self.assertEqual(report.status, self.status)
        geom = report.geom
        geom.transform(4326)
        self.assertAlmostEqual(report.geom.x, 4.0, 2)
        self.assertAlmostEqual(report.geom.y, 48.5, 2)
        self.assertEqual(report.last_author, self.user)
        return report

    def test_post(self):
        token = self.authenticate(self.user)
        list_url = "/api/report/drf/reports?format=gtam"

        response = self.client.post(
            list_url,
            self._get_data(),
            content_type="application/json",
            headers={"Authorization": token},
        )
        response_data = response.json()

        self.assertEqual(response.status_code, 201)

        report_id = response_data["id"]
        report = self._check_data(report_id)
        self.assertEqual(report.creator, self.user)

    def test_patch(self):
        token = self.authenticate(self.user)

        report_id = self.report.id
        list_url = f"/api/report/drf/reports/{report_id}?format=gtam"

        response = self.client.patch(
            list_url,
            self._get_data(),
            content_type="application/json",
            headers={"Authorization": token},
        )

        self.assertEqual(response.status_code, 200)
        self._check_data(report_id)
