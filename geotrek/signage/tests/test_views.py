import csv
import json
from collections import OrderedDict
from io import StringIO

import mercantile
from django.contrib.auth.models import Permission, User
from django.contrib.contenttypes.models import ContentType
from django.test import RequestFactory, TestCase
from django.test.utils import override_settings
from django.urls import reverse
from django.utils.translation import gettext
from mapentity.tests import SuperUserFactory, UserFactory

from geotrek.authent.tests.factories import (
    PathManagerFactory,
    StructureFactory,
    UserProfileFactory,
)
from geotrek.common.tests import (
    CommonMultiActionsViewsPublishedMixin,
    CommonMultiActionViewsMixin,
    CommonMultiActionViewsStructureMixin,
    CommonTest,
)
from geotrek.common.tests.factories import AccessMeanFactory, OrganismFactory
from geotrek.common.tests.mixins import AttachmentTestMixin
from geotrek.core.tests.factories import PathFactory
from geotrek.signage.models import (
    Blade,
    BladeCondition,
    BladeType,
    Color,
    Direction,
    Sealing,
    Signage,
    SignageCondition,
    SignageType,
)
from geotrek.signage.tests.factories import (
    BladeColorFactory,
    BladeConditionFactory,
    BladeDirectionFactory,
    BladeFactory,
    BladeTypeFactory,
    LineDirectionFactory,
    LineFactory,
    SealingFactory,
    SignageConditionFactory,
    SignageFactory,
    SignageTypeFactory,
)
from geotrek.signage.views import BladeCreate


class SignageTest(TestCase):
    def test_helpers(self):
        p = PathFactory.create()
        self.assertEqual(len(p.signages), 0)
        sign = SignageFactory.create(paths=[(p, 0.5, 0.5)])
        self.assertCountEqual(p.signages, [sign])


class SignageTemplatesTest(TestCase):
    def setUp(self):
        self.login()

    def login(self):
        user = User.objects.create_superuser(
            "test", "test@example.com", password="test"
        )
        self.client.force_login(user=user)

    def tearDown(self):
        self.client.logout()

    @override_settings(DIRECTION_ON_LINES_ENABLED=True)
    def test_direction_field_on_each_line_on_detail_page_when_direction_on_lines_enabled(
        self,
    ):
        line_1 = LineFactory.create(
            number=2,
            direction=LineDirectionFactory.create(label="A direction on the line 1"),
        )
        line_2 = LineFactory.create(
            number=3,
            direction=LineDirectionFactory.create(label="A direction on the line 2"),
        )
        blade = BladeFactory.create(
            direction=BladeDirectionFactory.create(label="A direction on the blade"),
        )
        blade.lines.add(line_1, line_2)

        response = self.client.get(blade.signage.get_detail_url())

        self.assertNotContains(response, "A direction on the blade")
        self.assertContains(response, gettext("Direction"))
        self.assertContains(response, "A direction on the line 1")
        self.assertContains(response, "A direction on the line 2")


class SignageReferencesTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user_structure = StructureFactory.create()
        cls.other_structure = StructureFactory.create()

        cls.signage_conditions = SignageConditionFactory.create()
        cls.signage_type = SignageTypeFactory.create()
        cls.signage_sealing = SealingFactory.create()
        cls.blade_direction = BladeDirectionFactory.create()
        cls.blade_type = BladeTypeFactory.create()
        cls.blade_color = BladeColorFactory.create()
        cls.blade_conditions = BladeConditionFactory.create()

        cls.user_structure_signage_conditions = SignageConditionFactory.create(
            structure=cls.user_structure
        )
        cls.user_structure_signage_type = SignageTypeFactory.create(
            structure=cls.user_structure
        )
        cls.user_structure_signage_sealing = SealingFactory.create(
            structure=cls.user_structure
        )
        cls.user_structure_blade_type = BladeTypeFactory.create(
            structure=cls.user_structure
        )
        cls.user_structure_blade_conditions = BladeConditionFactory.create(
            structure=cls.user_structure
        )

        cls.other_structure_signage_conditions = SignageConditionFactory.create(
            structure=cls.other_structure
        )
        cls.other_structure_signage_type = SignageTypeFactory.create(
            structure=cls.other_structure
        )
        cls.other_structure_signage_sealing = SealingFactory.create(
            structure=cls.other_structure
        )
        cls.other_structure_blade_type = BladeTypeFactory.create(
            structure=cls.other_structure
        )
        cls.other_structure_blade_conditions = BladeConditionFactory.create(
            structure=cls.other_structure
        )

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
            reverse("signage:signage_references"), headers={"Authorization": token}
        )
        data = r.json()

        self.assertEqual(
            len(data["signagecondition"]), SignageCondition.objects.all().count() - 1
        )
        self.assertEqual(
            len(data["signagetype"]), SignageType.objects.all().count() - 1
        )
        self.assertEqual(len(data["sealing"]), Sealing.objects.all().count() - 1)
        self.assertEqual(len(data["direction"]), Direction.objects.all().count())
        self.assertEqual(len(data["bladetype"]), BladeType.objects.all().count() - 1)
        self.assertEqual(len(data["color"]), Color.objects.all().count())
        self.assertEqual(
            len(data["bladecondition"]), BladeCondition.objects.all().count() - 1
        )
        self.assertCountEqual(
            data["signagecondition"],
            [
                {
                    "id": self.signage_conditions.id,
                    "name": self.signage_conditions.label,
                },
                {
                    "id": self.user_structure_signage_conditions.id,
                    "name": self.user_structure_signage_conditions.label,
                },
            ],
        )
        self.assertCountEqual(
            data["signagetype"],
            [
                {"id": self.signage_type.id, "name": self.signage_type.label},
                {
                    "id": self.user_structure_signage_type.id,
                    "name": self.user_structure_signage_type.label,
                },
            ],
        )
        self.assertCountEqual(
            data["sealing"],
            [
                {"id": self.signage_sealing.id, "name": self.signage_sealing.label},
                {
                    "id": self.user_structure_signage_sealing.id,
                    "name": self.user_structure_signage_sealing.label,
                },
            ],
        )
        self.assertCountEqual(
            data["direction"],
            [
                {"id": self.blade_direction.id, "name": self.blade_direction.label},
            ],
        )
        self.assertCountEqual(
            data["bladetype"],
            [
                {"id": self.blade_type.id, "name": self.blade_type.label},
                {
                    "id": self.user_structure_blade_type.id,
                    "name": self.user_structure_blade_type.label,
                },
            ],
        )
        self.assertCountEqual(
            data["color"],
            [
                {"id": self.blade_color.id, "name": self.blade_color.label},
            ],
        )
        self.assertCountEqual(
            data["bladecondition"],
            [
                {"id": self.blade_conditions.id, "name": self.blade_conditions.label},
                {
                    "id": self.user_structure_blade_conditions.id,
                    "name": self.user_structure_blade_conditions.label,
                },
            ],
        )
        self.assertEqual(
            data["pictogram"], {"url": "http://testserver/static/images/signage.png"}
        )

    def test_data_as_superuser(self):
        token = self.authenticate(self.superuser)
        r = self.client.get(
            reverse("signage:signage_references"), headers={"Authorization": token}
        )
        data = r.json()

        self.assertEqual(
            len(data["signagecondition"]), SignageCondition.objects.all().count()
        )
        self.assertEqual(len(data["signagetype"]), SignageType.objects.all().count())
        self.assertEqual(len(data["sealing"]), Sealing.objects.all().count())
        self.assertEqual(len(data["direction"]), Direction.objects.all().count())
        self.assertEqual(len(data["bladetype"]), BladeType.objects.all().count())
        self.assertEqual(len(data["color"]), Color.objects.all().count())
        self.assertEqual(
            len(data["bladecondition"]), BladeCondition.objects.all().count()
        )
        self.assertCountEqual(
            data["signagecondition"],
            [
                {
                    "id": self.signage_conditions.id,
                    "name": self.signage_conditions.label,
                },
                {
                    "id": self.user_structure_signage_conditions.id,
                    "name": self.user_structure_signage_conditions.label,
                },
                {
                    "id": self.other_structure_signage_conditions.id,
                    "name": self.other_structure_signage_conditions.label,
                },
            ],
        )
        self.assertCountEqual(
            data["signagetype"],
            [
                {"id": self.signage_type.id, "name": self.signage_type.label},
                {
                    "id": self.user_structure_signage_type.id,
                    "name": self.user_structure_signage_type.label,
                },
                {
                    "id": self.other_structure_signage_type.id,
                    "name": self.other_structure_signage_type.label,
                },
            ],
        )
        self.assertCountEqual(
            data["sealing"],
            [
                {"id": self.signage_sealing.id, "name": self.signage_sealing.label},
                {
                    "id": self.user_structure_signage_sealing.id,
                    "name": self.user_structure_signage_sealing.label,
                },
                {
                    "id": self.other_structure_signage_sealing.id,
                    "name": self.other_structure_signage_sealing.label,
                },
            ],
        )
        self.assertCountEqual(
            data["direction"],
            [
                {"id": self.blade_direction.id, "name": self.blade_direction.label},
            ],
        )
        self.assertCountEqual(
            data["bladetype"],
            [
                {"id": self.blade_type.id, "name": self.blade_type.label},
                {
                    "id": self.user_structure_blade_type.id,
                    "name": self.user_structure_blade_type.label,
                },
                {
                    "id": self.other_structure_blade_type.id,
                    "name": self.other_structure_blade_type.label,
                },
            ],
        )
        self.assertCountEqual(
            data["color"],
            [
                {"id": self.blade_color.id, "name": self.blade_color.label},
            ],
        )
        self.assertCountEqual(
            data["bladecondition"],
            [
                {"id": self.blade_conditions.id, "name": self.blade_conditions.label},
                {
                    "id": self.user_structure_blade_conditions.id,
                    "name": self.user_structure_blade_conditions.label,
                },
                {
                    "id": self.other_structure_blade_conditions.id,
                    "name": self.other_structure_blade_conditions.label,
                },
            ],
        )
        self.assertEqual(
            data["pictogram"], {"url": "http://testserver/static/images/signage.png"}
        )


class SignageGTAMTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.blade = BladeFactory.create()
        cls.signage = cls.blade.signage
        cls.signage.access = AccessMeanFactory.create()
        cls.signage.save()

        cls.structure = StructureFactory.create()
        cls.access = AccessMeanFactory.create()
        cls.manager = OrganismFactory.create()
        cls.signage_conditions = SignageConditionFactory.create()
        cls.signage_type = SignageTypeFactory.create()
        cls.signage_sealing = SealingFactory.create()
        cls.blade_direction = BladeDirectionFactory.create()
        cls.blade_type = BladeTypeFactory.create()
        cls.blade_color = BladeColorFactory.create()
        cls.blade_conditions = BladeConditionFactory.create()

        cls.superuser = SuperUserFactory.create(password="password")
        UserProfileFactory(user=cls.superuser, structure=cls.structure)

        cls.user = UserFactory.create(password="password")
        UserProfileFactory(user=cls.user, structure=cls.structure)
        cls.user.user_permissions.add(Permission.objects.get(codename="add_signage"))
        cls.user.user_permissions.add(Permission.objects.get(codename="change_signage"))

        cls.list_url = "/api/signage/drf/signages?format=gtam"
        cls.detail_url = f"/api/signage/drf/signages/{cls.signage.id}?format=gtam"

        cls.signage_foreign_keys = [
            ("manager", OrganismFactory),
            ("sealing", SealingFactory),
            ("type", SignageTypeFactory),
        ]

        cls.signage_many_to_many = [
            ("conditions", SignageConditionFactory),
        ]

        cls.blade_foreign_keys = [
            ("direction", BladeDirectionFactory),
            ("type", BladeTypeFactory),
            ("color", BladeColorFactory),
        ]

        cls.blade_many_to_many = [
            ("conditions", BladeConditionFactory),
        ]

    def authenticate(self, user):
        r = self.client.post(
            reverse("common:token_obtain_pair"),
            data={"username": user.username, "password": "password"},
        )
        data = r.json()
        return f"Bearer {data['access']}"

    def test_list_signages(self):
        token = self.authenticate(self.superuser)
        list_url = "/api/signage/drf/signages?format=gtam"
        response = self.client.get(list_url, headers={"Authorization": token})
        data = response.json()

        signages = [
            {
                "id": self.signage.id,
                "geom": {"type": "Point", "coordinates": [3.0, 46.5]},
                "date_insert": self.signage.date_insert.isoformat().replace(
                    "+00:00", "Z"
                ),
                "date_update": self.signage.date_update.isoformat().replace(
                    "+00:00", "Z"
                ),
                "published": self.signage.published,
                "name": self.signage.name,
                "description": self.signage.description,
                "implantation_year": self.signage.implantation_year,
                "code": self.signage.code,
                "printed_elevation": self.signage.printed_elevation,
                "blades": [
                    {
                        "id": self.blade.id,
                        "number": self.blade.number,
                        "direction": {
                            "id": self.blade.direction.id,
                            "name": self.blade.direction.label,
                        },
                        "type": {
                            "id": self.blade.type.id,
                            "name": self.blade.type.label,
                        },
                        "color": {
                            "id": self.blade.color.id,
                            "name": self.blade.color.label,
                        },
                        "conditions": [
                            {
                                "id": self.blade.conditions.first().id,
                                "name": self.blade.conditions.first().label,
                            }
                        ],
                        "lines": [
                            {
                                "id": self.blade.lines.first().id,
                                "number": self.blade.lines.first().number,
                                "text": self.blade.lines.first().text,
                                "distance": str(self.blade.lines.first().distance),
                                "time": "00:42:30",
                            }
                        ],
                    }
                ],
                "structure": {
                    "id": self.signage.structure.id,
                    "name": self.signage.structure.name,
                },
                "access": {
                    "id": self.signage.access.id,
                    "name": self.signage.access.label,
                },
                "manager": {
                    "id": self.signage.manager.id,
                    "name": self.signage.manager.organism,
                },
                "sealing": {
                    "id": self.signage.sealing.id,
                    "name": self.signage.sealing.label,
                },
                "type": {"id": self.signage.type.id, "name": self.signage.type.label},
                "conditions": [
                    {
                        "id": self.signage.conditions.first().id,
                        "name": self.signage.conditions.first().label,
                    }
                ],
            }
        ]
        self.assertEqual(data, signages)

    def _get_data(self):
        data = {
            "geom": {"type": "Point", "coordinates": [3.0, 46.5]},
            "published": False,
            "name": "toto",
            "description": "description",
            "implantation_year": 497,
            "code": "AAAA",
            "printed_elevation": "790",
            "blades": [],
            "structure_id": self.structure.id,
            "access_id": self.access.id,
            "manager_id": self.manager.id,
            "sealing_id": self.signage_sealing.id,
            "type_id": self.signage_type.id,
            "conditions_id": [self.signage_conditions.id],
        }

        return data

    def _check_data(self, signage_id):
        signage = Signage.objects.get(pk=signage_id)
        self.assertEqual(signage.published, False)
        self.assertEqual(signage.name, "toto")
        self.assertEqual(signage.description, "description")
        self.assertEqual(signage.implantation_year, 497)
        self.assertEqual(signage.code, "AAAA")
        self.assertEqual(signage.printed_elevation, 790)
        self.assertEqual(signage.structure, self.structure)
        self.assertEqual(signage.access, self.access)
        self.assertEqual(signage.manager, self.manager)
        self.assertEqual(signage.sealing, self.signage_sealing)
        self.assertEqual(signage.type, self.signage_type)
        self.assertEqual(list(signage.conditions.all()), [self.signage_conditions])
        geom = signage.geom
        geom.transform(4326)
        self.assertAlmostEqual(geom.x, 3.0, 2)
        self.assertAlmostEqual(geom.y, 46.5, 2)
        self.assertEqual(signage.last_author, self.superuser)
        return signage

    def test_create_signage(self):
        token = self.authenticate(self.superuser)

        response = self.client.post(
            self.list_url,
            json.dumps(self._get_data()),
            content_type="application/json",
            headers={"Authorization": token},
        )
        response_data = response.json()

        self.assertEqual(response.status_code, 201)

        signage_id = response_data["id"]
        signage = self._check_data(signage_id)
        self.assertEqual(signage.creator, self.superuser)
        self.assertEqual(response_data["geom"], self._get_data()["geom"])

    def test_post_with_linear_geom(self):
        token = self.authenticate(self.superuser)

        data = self._get_data()
        data["geom"] = {"type": "LineString", "coordinates": [[3.0, 46.5], [4.0, 47.5]]}

        response = self.client.post(
            self.list_url,
            data,
            content_type="application/json",
            headers={"Authorization": token},
        )
        response_data = response.json()

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response_data["geom"], ["New signage geometry must be points"])

    def test_patch(self):
        token = self.authenticate(self.superuser)

        response = self.client.patch(
            self.detail_url,
            json.dumps(self._get_data()),
            content_type="application/json",
            headers={"Authorization": token},
        )

        self.assertEqual(response.status_code, 200)
        self._check_data(self.signage.id)

    def test_patch_with_linear_geom(self):
        token = self.authenticate(self.superuser)

        data = {
            "geom": {"type": "LineString", "coordinates": [[3.0, 46.5], [4.0, 47.5]]}
        }

        response = self.client.patch(
            self.detail_url,
            data,
            content_type="application/json",
            headers={"Authorization": token},
        )
        response_data = response.json()

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response_data["geom"], ["New signage geometry must be points"])

    def _test_structure_post(self, user):
        token = self.authenticate(user)
        structure = StructureFactory.create()

        data = self._get_data()
        data["structure_id"] = structure.id

        response = self.client.post(
            self.list_url,
            json.dumps(data),
            content_type="application/json",
            headers={"Authorization": token},
        )
        response_data = response.json()

        self.assertEqual(response.status_code, 201)

        signage_id = response_data["id"]
        signage = Signage.objects.get(pk=signage_id)

        return signage, structure

    def _test_structure_patch(self, user):
        token = self.authenticate(user)

        structure = StructureFactory.create()

        response = self.client.patch(
            self.detail_url,
            {"structure_id": structure.id},
            content_type="application/json",
            headers={"Authorization": token},
        )
        self.assertEqual(response.status_code, 200)

        return structure

    def test_structure_as_superuser_post(self):
        signage, structure = self._test_structure_post(self.superuser)
        self.assertEqual(signage.structure, structure)

    def test_structure_as_superuser_patch(self):
        structure = self._test_structure_patch(self.superuser)

        self.signage.refresh_from_db()
        self.assertEqual(self.signage.structure, structure)

    def test_structure_as_user_post(self):
        signage, _ = self._test_structure_post(self.user)
        self.assertEqual(signage.structure, self.user.profile.structure)

    def test_structure_as_user_patch(self):
        self._test_structure_patch(self.user)

        self.signage.refresh_from_db()
        self.assertEqual(self.signage.structure, self.user.profile.structure)

    def _test_foreign_key_structure_post(
        self, user, new_structure=True, status_code=201
    ):
        token = self.authenticate(user)

        structure = (
            StructureFactory.create() if new_structure else user.profile.structure
        )

        data = self._get_data()

        foreign_keys_data = {}
        for attribute, factory in self.signage_foreign_keys:
            foreign_keys_data[attribute] = factory.create(structure=structure)
            data[f"{attribute}_id"] = foreign_keys_data[attribute].id

        many_to_many_data = {}
        for attribute, factory in self.signage_many_to_many:
            many_to_many_data[attribute] = [
                factory.create(structure=structure),
                factory.create(structure=structure),
            ]
            data[f"{attribute}_id"] = [
                instance.id for instance in many_to_many_data[attribute]
            ]

        response = self.client.post(
            self.list_url,
            json.dumps(data),
            content_type="application/json",
            headers={"Authorization": token},
        )
        response_data = response.json()

        self.assertEqual(response.status_code, status_code)

        signage_id = response_data.get("id", None)
        signage = Signage.objects.get(pk=signage_id) if signage_id else None

        return signage, foreign_keys_data, many_to_many_data, response.json()

    def _test_foreign_key_structure_patch(
        self, user, new_structure=True, status_code=200
    ):
        token = self.authenticate(user)

        structure = (
            StructureFactory.create() if new_structure else user.profile.structure
        )

        data = {}

        foreign_keys_data = {}
        for attribute, factory in self.signage_foreign_keys:
            foreign_keys_data[attribute] = factory.create(structure=structure)
            data[f"{attribute}_id"] = foreign_keys_data[attribute].id

        many_to_many_data = {}
        for attribute, factory in self.signage_many_to_many:
            many_to_many_data[attribute] = [
                factory.create(structure=structure),
                factory.create(structure=structure),
            ]
            data[f"{attribute}_id"] = [
                instance.id for instance in many_to_many_data[attribute]
            ]

        response = self.client.patch(
            self.detail_url,
            json.dumps(data),
            content_type="application/json",
            headers={"Authorization": token},
        )
        self.assertEqual(response.status_code, status_code)

        return foreign_keys_data, many_to_many_data, response.json()

    def test_foreign_key_structure_as_superuser_post(self):
        signage, foreign_keys_data, many_to_many_data, _ = (
            self._test_foreign_key_structure_post(self.superuser)
        )

        for attribute, value in foreign_keys_data.items():
            self.assertEqual(getattr(signage, attribute), value)

        for attribute, value in many_to_many_data.items():
            self.assertCountEqual(list(getattr(signage, attribute).all()), value)

    def test_foreign_key_structure_as_superuser_patch(self):
        foreign_keys_data, many_to_many_data, _ = (
            self._test_foreign_key_structure_patch(self.superuser)
        )

        self.signage.refresh_from_db()
        for attribute, value in foreign_keys_data.items():
            self.assertEqual(getattr(self.signage, attribute), value)

        for attribute, value in many_to_many_data.items():
            self.assertCountEqual(list(getattr(self.signage, attribute).all()), value)

    def test_foreign_key_structure_as_user_with_correspondant_structure_post(self):
        """
        User can assign foreign key values if the selected values are related to the user structure
        """
        signage, foreign_keys_data, many_to_many_data, _ = (
            self._test_foreign_key_structure_post(self.user, new_structure=False)
        )

        for attribute, value in foreign_keys_data.items():
            self.assertEqual(getattr(signage, attribute), value)

        for attribute, value in many_to_many_data.items():
            self.assertCountEqual(list(getattr(signage, attribute).all()), value)

    def test_foreign_key_structure_as_user_with_correspondant_structure_patch(self):
        """
        User can change foreign key values if the selected values are related to the user structure
        """
        foreign_keys_data, many_to_many_data, _ = (
            self._test_foreign_key_structure_patch(self.user, new_structure=False)
        )

        self.signage.refresh_from_db()
        for attribute, value in foreign_keys_data.items():
            self.assertEqual(getattr(self.signage, attribute), value)

        for attribute, value in many_to_many_data.items():
            self.assertCountEqual(list(getattr(self.signage, attribute).all()), value)

    def test_foreign_key_structure_as_user_without_correspondant_structure_post(self):
        """
        User cannot assign foreign key values if the selected values are not related to the user structure or not related to a structure
        """
        _, fk_data, m2m_data, response_data = self._test_foreign_key_structure_post(
            self.user, status_code=400
        )

        error_msg = {
            "sealing_id": [
                f'Invalid pk "{fk_data["sealing"].id}" - object does not exist.'
            ],
            "type_id": [f'Invalid pk "{fk_data["type"].id}" - object does not exist.'],
            "conditions_id": [
                f'Invalid pk "{m2m_data["conditions"][0].id}" - object does not exist.'
            ],
        }
        self.assertEqual(response_data, error_msg)

    def test_foreign_key_structure_as_user_without_correspondant_structure_patch(self):
        """
        User cannot change foreign key values if the selected values are not related to the user structure or not related to a structure
        """
        foreign_keys_data = {}
        for attribute, _ in self.signage_foreign_keys:
            foreign_keys_data[attribute] = getattr(self.signage, attribute)

        many_to_many_data = {}
        for attribute, _ in self.signage_many_to_many:
            many_to_many_data[attribute] = list(getattr(self.signage, attribute).all())

        fk_data, m2m_data, response_data = self._test_foreign_key_structure_patch(
            self.user, status_code=400
        )

        error_msg = {
            "sealing_id": [
                f'Invalid pk "{fk_data["sealing"].id}" - object does not exist.'
            ],
            "type_id": [f'Invalid pk "{fk_data["type"].id}" - object does not exist.'],
            "conditions_id": [
                f'Invalid pk "{m2m_data["conditions"][0].id}" - object does not exist.'
            ],
        }
        self.assertEqual(response_data, error_msg)

        self.signage.refresh_from_db()
        for attribute, value in foreign_keys_data.items():
            self.assertEqual(getattr(self.signage, attribute), value)

        for attribute, value in many_to_many_data.items():
            self.assertCountEqual(list(getattr(self.signage, attribute).all()), value)


class BladeViewsTest(CommonTest):
    model = Blade
    modelfactory = BladeFactory
    userfactory = PathManagerFactory
    expected_json_geom = {"type": "Point", "coordinates": [3.0, 46.5]}
    extra_column_list = ["type", "eid"]
    expected_column_list_extra = ["id", "number", "type", "eid"]
    expected_column_formatlist_extra = ["id", "type", "eid"]

    def get_expected_geojson_geom(self):
        return self.expected_json_geom

    def get_expected_geojson_attrs(self):
        return {
            "id": self.obj.pk,
            "number": self.obj.number,
        }

    def get_expected_datatables_attrs(self):
        return {
            "color": self.obj.color.label,
            "direction": self.obj.direction.label,
            "id": self.obj.pk,
            "number": self.obj.number_display,
            "type": self.obj.type.label,
        }

    def get_bad_data(self):
        return OrderedDict(
            [
                ("number", ""),
                ("lines-TOTAL_FORMS", "0"),
                ("lines-INITIAL_FORMS", "1"),
                ("lines-MAX_NUM_FORMS", "0"),
            ]
        ), "This field is required."

    def get_good_data(self):
        good_data = {
            "number": "2",
            "type": BladeTypeFactory.create().pk,
            "conditions": BladeConditionFactory.create().pk,
            "direction": BladeDirectionFactory.create().pk,
            "color": BladeColorFactory.create().pk,
            "lines-TOTAL_FORMS": "2",
            "lines-INITIAL_FORMS": "0",
            "lines-MAX_NUM_FORMS": "1000",
            "lines-MIN_NUM_FORMS": "",
            "lines-0-number": "2",
            "lines-0-text": "Text 0",
            "lines-0-distance": "10",
            "lines-0-pictogram_name": "toto",
            "lines-0-time": "00:01:00",
            "lines-0-id": "",
            "lines-0-DELETE": "",
            "lines-1-number": "3",
            "lines-1-text": "Text 1",
            "lines-1-distance": "0.2",
            "lines-1-pictogram_name": "coucou",
            "lines-1-time": "00:00:10",
            "lines-1-id": "",
            "lines-1-DELETE": "",
        }
        signage = SignageFactory.create()
        good_data["topology"] = '{"lat": 5.1, "lng": 6.6}'
        good_data["signage"] = signage.pk

        return good_data

    def get_expected_popup_content(self):
        return (
            f'<div class="d-flex flex-column justify-content-center">\n'
            f'    <p class="text-center m-0 p-1"><strong>{str(self.obj)}</strong></p>\n    \n'
            f'        <p class="m-0 p-1">\n'
            f"            {str(self.obj.type)}<br>\n"
            f"        </p>\n    \n"
            f'    <a id="detail-btn" href="/blade/{self.obj.pk}/" class="btn btn-sm btn-info mt-2">Detail sheet</a>\n'
            f"</div>"
        )

    def _post_add_form(self):
        signa = SignageFactory.create()
        self._post_form(self._get_add_url() + f"?signage={signa.pk}")

    def _check_update_geom_permission(self, response):
        """Don't test because a blade has no geom"""

    def test_creation_form_on_signage(self):
        signa = SignageFactory.create()
        signage = f"{signa}"

        response = self.client.get(Blade.get_add_url() + f"?signage={signa.pk}")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, signage)
        form = response.context["form"]
        self.assertEqual(form.initial["signage"], signa)
        # Should be able to save form successfully
        data = self.get_good_data()
        data["signage"] = signa.pk
        response = self.client.post(Blade.get_add_url() + f"?signage={signa.pk}", data)
        self.assertEqual(response.status_code, 302)

    def test_delete_redirection(self):
        signage = SignageFactory.create()
        blade = BladeFactory.create(signage=signage)

        response = self.client.post(Blade.get_delete_url(blade))
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, signage.get_detail_url(), status_code=302)

    def test_structure_is_set(self):
        signa = SignageFactory.create()

        response = self.client.post(
            self._get_add_url() + f"?signage={signa.pk}", self.get_good_data()
        )
        self.assertEqual(response.status_code, 302)
        obj = self.model.objects.last()
        self.assertEqual(obj.structure, self.user.profile.structure)

    def test_basic_format_not_ascii(self):
        signage = SignageFactory.create(name="ééé")
        BladeFactory.create(signage=signage)
        for fmt in ("csv", "shp", "gpx"):
            response = self.client.get(
                self.model.get_format_list_url() + "?format=" + fmt
            )
            self.assertEqual(response.status_code, 200, "")

    def test_csv_format_with_lines(self):
        signage = SignageFactory.create(name="ééé")
        blade = BladeFactory.create(signage=signage)
        blade.lines.all().delete()
        LineFactory.create(blade=blade, number=3)
        LineFactory.create(blade=blade, number=2)
        response = self.client.get(self.model.get_format_list_url() + "?format=csv")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.content.split(b"\r\n")[0],
            b"ID,City,Signage,Printed elevation,Code,Type,Color,"
            b"Direction,Condition,"
            b"Coordinates (WGS 84 / Pseudo-Mercator),"
            b"Number 1,Text 1,"
            b"Distance 1,Time 1,Pictograms 1,"
            b"Number 2,Text 2,"
            b"Distance 2,Time 2,Pictograms 2",
        )

    def test_set_structure_with_permission(self):
        # The structure do not change because it changes with the signage form.
        # Need to check blade structure and line
        perm = Permission.objects.get(codename="can_bypass_structure")
        self.user.user_permissions.add(perm)
        structure = StructureFactory()
        self.assertNotEqual(structure, self.user.profile.structure)
        signage = SignageFactory(structure=structure)
        data = self.get_good_data()
        data["signage"] = signage.pk
        data["structure"] = self.user.profile.structure.pk
        response = self.client.post(f"{Blade.get_add_url()}?signage={signage.pk}", data)
        self.assertEqual(response.status_code, 302)
        obj = self.model.objects.last()
        self.assertEqual(obj.signage.structure, structure)

    def test_structure_is_not_changed_without_permission(self):
        structure = StructureFactory()
        self.assertNotEqual(structure, self.user.profile.structure)
        self.assertFalse(self.user.has_perm("authent.can_bypass_structure"))
        obj = self.modelfactory.create(signage__structure=structure)
        result = self.client.post(obj.get_update_url(), self.get_good_data())
        self.assertEqual(result.status_code, 302)
        self.assertEqual(self.model.objects.first().structure, structure)

    @override_settings(DIRECTION_ON_LINES_ENABLED=True)
    def test_direction_field_is_hidden_on_blade_list_when_direction_on_lines_enabled(
        self,
    ):
        BladeFactory.create()

        response = self.client.get(Blade.get_datatablelist_url())

        data = json.loads(response.content)
        blade_repr = data["data"][0]
        self.assertNotIn("direction", blade_repr)

    @override_settings(
        DIRECTION_ON_LINES_ENABLED=True,
        COLUMNS_LISTS={"blade_view": ["direction", "conditions"]},
    )
    def test_direction_custom_field_is_hidden_on_blade_list_when_direction_on_lines_enabled(
        self,
    ):
        BladeFactory.create()

        response = self.client.get(Blade.get_datatablelist_url())

        data = json.loads(response.content)
        blade_repr = data["data"][0]
        self.assertNotIn("direction", blade_repr)
        self.assertIn("conditions", blade_repr)

    def test_direction_field_visibility_on_blade_csv_format(self):
        BladeFactory.create()

        response = self.client.get(Blade.get_format_list_url() + "?format=csv")

        lines = list(
            csv.reader(StringIO(response.content.decode("utf-8")), delimiter=",")
        )
        self.assertIn("Direction", lines[0])
        self.assertIn("Blade direction", lines[1])
        self.assertNotIn("Direction 1", lines[0])
        self.assertNotIn("Line direction", lines[1])

    @override_settings(DIRECTION_ON_LINES_ENABLED=True)
    def test_direction_field_visibility_on_blade_csv_format_when_direction_on_lines_enabled(
        self,
    ):
        BladeFactory.create()

        response = self.client.get(Blade.get_format_list_url() + "?format=csv")

        lines = list(
            csv.reader(StringIO(response.content.decode("utf-8")), delimiter=",")
        )
        self.assertNotIn("Direction", lines[0])
        self.assertNotIn("Blade direction", lines[1])
        self.assertIn("Direction 1", lines[0])
        self.assertIn("Line direction", lines[1])

    def test_vector_tiles(self):
        BladeFactory.create()
        tile = mercantile.tile(3.0, 46.5, 10)
        mvt_url = reverse(
            "signage:blade-drf-mvt", kwargs={"z": tile.z, "x": tile.x, "y": tile.y}
        )
        response = self.client.get(mvt_url)
        self.assertEqual(response.status_code, 200)
        self.assertGreater(len(response.content), 0)

        empty_mvt_url = reverse(
            "signage:blade-drf-mvt", kwargs={"z": 10, "x": 0, "y": 0}
        )
        empty_response = self.client.get(empty_mvt_url)
        self.assertEqual(empty_response.status_code, 204)
        self.assertEqual(empty_response.content, b"")

        tilejson_url = reverse("signage:blade-drf-tilejson")
        tilejson_response = self.client.get(tilejson_url)
        self.assertEqual(tilejson_response.status_code, 200)
        tilejson = tilejson_response.json()
        self.assertEqual(tilejson["vector_layers"][0]["fields"], {"number": "String"})


class BladeTemplatesTest(TestCase):
    def setUp(self):
        self.login()

    def login(self):
        user = User.objects.create_superuser(
            "test", "test@example.com", password="test"
        )
        self.client.force_login(user=user)

    def tearDown(self):
        self.client.logout()

    def test_direction_field_visibility_on_detail_page(self):
        blade = BladeFactory.create(
            direction=BladeDirectionFactory.create(label="A direction on the blade")
        )
        line = blade.lines.first()
        line.direction = BladeDirectionFactory.create(label="A direction on the line")
        line.save()

        response = self.client.get(blade.get_detail_url())

        self.assertContains(response, "A direction on the blade")
        self.assertNotContains(response, "A direction on the line")

    @override_settings(DIRECTION_ON_LINES_ENABLED=True)
    def test_direction_field_visibility_on_detail_page_when_direction_on_lines_enabled(
        self,
    ):
        blade = BladeFactory.create(
            direction=BladeDirectionFactory.create(label="A direction on the blade")
        )
        line = blade.lines.first()
        line.direction = BladeDirectionFactory.create(label="A direction on the line")
        line.save()

        response = self.client.get(blade.get_detail_url())

        self.assertNotContains(response, "A direction on the blade")
        self.assertContains(response, "A direction on the line")


class SignageViewsTest(AttachmentTestMixin, CommonTest):
    model = Signage
    modelfactory = SignageFactory
    userfactory = PathManagerFactory
    expected_json_geom = {"type": "Point", "coordinates": [3.0, 46.5]}
    extra_column_list = ["type", "eid"]
    expected_column_list_extra = ["id", "name", "type", "eid"]
    expected_column_formatlist_extra = ["id", "type", "eid"]

    def get_expected_geojson_geom(self):
        return self.expected_json_geom

    def get_expected_geojson_attrs(self):
        return {
            "id": self.obj.pk,
            "name": self.obj.name,
            "published": True,
        }

    def get_expected_datatables_attrs(self):
        return {
            "code": self.obj.code,
            "conditions": ", ".join(
                list(self.obj.conditions.values_list("label", flat=True))
            ),
            "id": self.obj.pk,
            "name": self.obj.name_display,
            "type": self.obj.type.label,
        }

    def get_good_data(self):
        blade = BladeFactory.create()
        good_data = {
            "name_fr": "test",
            "name_en": "test_en",
            "description_fr": "oh",
            "publication_date": "2020-03-17",
            "type": SignageTypeFactory.create().pk,
            "conditions": SignageConditionFactory.create().pk,
            "blades-TOTAL_FORMS": "1",
            "blades-INITIAL_FORMS": "1",
            "blades-MIN_NUM_FORMS": "0",
            "blades-MAX_NUM_FORMS": "1000",
            "blades-0-id": blade.pk,
            "blades-0-number": "1",
            "blades-0-direction": blade.direction.pk,
            "blades-0-type": blade.type.pk,
            "blades-0-color": blade.color.pk,
            "blades-0-conditions": ",".join(
                [str(condition.pk) for condition in blade.conditions.all()]
            ),
        }
        PathFactory.create()
        good_data["geom"] = '{"type":"Point","coordinates":[3.0,46.5]}'
        good_data["geom_changed"] = "true"

        return good_data

    def get_bad_data(self):
        return {"geom": "doh!"}, gettext("Topology is not valid.")

    def get_expected_popup_content(self):
        return (
            f'<div class="d-flex flex-column justify-content-center">\n'
            f'    <p class="text-center m-0 p-1"><strong>{str(self.obj)}</strong></p>\n    \n'
            f'        <p class="m-0 p-1">\n'
            f"            {str(self.obj.type)}<br>\n"
            f"        </p>\n    \n"
            f'    <a id="detail-btn" href="/signage/{self.obj.pk}/" class="btn btn-sm btn-info mt-2">Detail sheet</a>\n'
            f"</div>"
        )

    def _check_update_geom_permission(self, response):
        pass

    def test_content_in_detail_page(self):
        signa = SignageFactory.create(description="<b>Beautiful !</b>")
        response = self.client.get(signa.get_detail_url())
        self.assertContains(response, "<b>Beautiful !</b>")
        self.assertContains(response, "(WGS 84 / Pseudo-Mercator)")

    def test_check_structure_or_none_related_are_visible(self):
        signagetype = SignageTypeFactory.create(structure=None)
        response = self.client.get(self.model.get_add_url())
        self.assertEqual(response.status_code, 200)
        self.assertTrue("form" in response.context)
        form = response.context["form"]
        type = form.fields["type"]
        self.assertTrue((signagetype.pk, str(signagetype)) in type.choices)

    def test_creating_blades_with_same_number(self):
        data = self.get_good_data()

        # add a blade with the same number
        data["blades-TOTAL_FORMS"] = "2"
        data["blades-1-id"] = ""
        data["blades-1-number"] = "1"
        data["blades-1-direction"] = BladeDirectionFactory.create().pk
        data["blades-1-type"] = BladeTypeFactory.create().pk
        data["blades-1-color"] = BladeColorFactory.create().pk

        response = self.client.post(self._get_add_url(), data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response, "This order number is already used by another blade."
        )

    def test_add_attachment(self):
        target = SignageFactory.create()
        content_type = ContentType.objects.get_for_model(target)
        self.validate_attachment_creation(
            "signage:signage-drf-add-attachment", target, content_type
        )


class SignageMultiActionsViewTest(
    CommonMultiActionsViewsPublishedMixin,
    CommonMultiActionViewsStructureMixin,
    CommonMultiActionViewsMixin,
    TestCase,
):
    model = Signage
    modelFactory = SignageFactory
    expected_fields = [
        "Published [fr]",
        "Published [en]",
        "Provider",
        "Related structure",
        "Access mean",
        "Manager",
        "Sealing",
        "Type",
    ]


class BladeMultiActionsViewTest(
    CommonMultiActionViewsStructureMixin,
    CommonMultiActionViewsMixin,
    TestCase,
):
    model = Blade
    modelFactory = BladeFactory
    expected_fields = [
        "Direction",
        "Type",
        "Color",
    ]

    @classmethod
    def create_items(cls, struct=None):
        cls.signage1 = SignageFactory.create(structure=struct)
        cls.signage2 = SignageFactory.create(structure=StructureFactory.create())
        cls.item1 = cls.modelFactory.create(signage=cls.signage1)
        cls.item2 = cls.modelFactory.create(signage=cls.signage2)

    def test_editable_fields_no_blades_no_signage(self):
        self.client.force_login(self.user)
        response = self.client.get(
            self.model.get_multi_update_url() + f"?pks={self.item1.pk}"
        )

        self.assertNotContains(response, "Blades\n")
        self.assertNotContains(response, "Signage\n")

    def test_blade_create_with_unknown_signage_404(self):
        view = BladeCreate()
        view.request = RequestFactory().get("/?signage=999999")
        with self.assertLogs("geotrek.signage.views", level="WARNING"):
            self.assertIsNone(view.get_signage())
