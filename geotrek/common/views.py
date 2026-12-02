import ast
import json
import mimetypes
import os
import pathlib
import re
from datetime import timedelta
from zipfile import ZipFile, is_zipfile

import redis
from django.apps import apps
from django.conf import settings
from django.contrib import messages
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth.decorators import (
    login_required,
    permission_required,
    user_passes_test,
)
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.models import Permission
from django.contrib.gis.db.models import Extent, GeometryField
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.db.models.functions import Cast
from django.http import Http404, HttpResponse, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.encoding import force_str
from django.utils.translation import gettext as _
from django.views import static
from django.views.decorators.http import require_http_methods, require_POST
from django.views.defaults import page_not_found
from django.views.generic import FormView, TemplateView, UpdateView, View
from django_celery_results.models import TaskResult
from django_large_image.rest import LargeImageFileDetailMixin
from large_image import config
from mapbox_baselayer.utils import get_map_base_layers, get_pmtiles
from mapentity import views as mapentity_views
from mapentity.helpers import api_bbox
from mapentity.registry import app_settings, registry
from mapentity.views import MapEntityFilter, MapEntityList
from paperclip import settings as settings_paperclip
from paperclip.views import _handle_attachment_form
from rest_framework import mixins, permissions, response, viewsets
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from geotrek import __version__
from geotrek.altimetry.models import Dem
from geotrek.celery import app as celery_app
from geotrek.common import models as common_models
from geotrek.common import serializers as common_serializers
from geotrek.common.filters import HDViewPointFilterSet
from geotrek.common.forms import (
    AttachmentAccessibilityForm,
    HDViewPointAnnotationForm,
    HDViewPointForm,
    ImportDatasetForm,
    ImportDatasetFormWithFile,
    ImportSuricateForm,
)
from geotrek.common.mixins.views import (
    BookletMixin,
    CompletenessMixin,
    DocumentPortalMixin,
    DocumentPublicMixin,
    ReferencesMixin,
)
from geotrek.common.permissions import PublicOrReadPermMixin, RelatedPublishedPermission
from geotrek.core.models import Path
from geotrek.feedback.parsers import SuricateParser

from .tasks import import_datas, import_datas_from_web
from .utils import maplibre_bounds
from .utils.import_celery import create_tmp_destination, discover_available_parsers
from .viewsets import GeotrekMapentityViewSet


def handler404(request, exception, template_name="404.html"):
    if "api/v2" in request.get_full_path():
        return JsonResponse({"page": "does not exist"}, status=404)
    return page_not_found(request, exception, template_name="404.html")


class DocumentPublic(
    DocumentPortalMixin,
    PublicOrReadPermMixin,
    DocumentPublicMixin,
    mapentity_views.MapEntityDocumentWeasyprint,
):
    pass


class DocumentBookletPublic(
    DocumentPortalMixin,
    PublicOrReadPermMixin,
    DocumentPublicMixin,
    BookletMixin,
    mapentity_views.MapEntityDocumentWeasyprint,
):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.template_name_suffix = "_public_booklet"


class MarkupPublic(
    PublicOrReadPermMixin,
    DocumentPublicMixin,
    mapentity_views.MapEntityMarkupWeasyprint,
):
    pass


#
# Concrete views
# ..............................


class JSSettings(mapentity_views.JSSettings):
    """Override mapentity base settings in order to provide
    Geotrek necessary stuff.
    """

    @method_decorator(login_required)
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)

    def get_context_data(self):
        dictsettings = super().get_context_data()
        # Add extra stuff (edition, labelling)
        dictsettings["map"].update(
            snap_distance=settings.SNAP_DISTANCE,
            paths_line_marker=settings.PATHS_LINE_MARKER,
            colorspool=settings.COLORS_POOL,
        )
        dictsettings["version"] = __version__
        dictsettings["showExtremities"] = settings.SHOW_EXTREMITIES
        dictsettings["showLabels"] = settings.SHOW_LABELS
        return dictsettings


class CheckExtentsView(LoginRequiredMixin, TemplateView):
    """
    This view allows administrators to visualize data and configured extents.

    Since it's the first, we implemented this in a very rough way. If there is
    to be more admin tools like this one. Move this to a separate Django app and
    style HTML properly.
    """

    template_name = "common/check_extents.html"

    def get_context_data(self, **kwargs):
        path_extent_native = Path.include_invisible.aggregate(
            extent=Extent("geom")
        ).get("extent")
        path_extent = api_bbox(path_extent_native or (0, 0, 0, 0))
        dem_extent_native = Dem.objects.aggregate(
            extent=Extent(Cast("rast", output_field=GeometryField(srid=settings.SRID)))
        ).get("extent")
        dem_extent = api_bbox(dem_extent_native or (0, 0, 0, 0))
        tiles_extent_native = settings.SPATIAL_EXTENT
        tiles_extent = api_bbox(tiles_extent_native)
        viewport_native = tuple(
            [coord for coords in settings.BOUNDS for coord in coords]
        )
        viewport = api_bbox(viewport_native, srid=settings.API_SRID)

        return dict(
            path_extent=maplibre_bounds(path_extent),
            path_extent_native=path_extent_native,
            dem_extent=maplibre_bounds(dem_extent) if dem_extent else None,
            dem_extent_native=dem_extent_native,
            tiles_extent=maplibre_bounds(tiles_extent),
            tiles_extent_native=tiles_extent_native,
            viewport=maplibre_bounds(viewport),
            viewport_native=viewport_native,
            CENTER=settings.CENTER,
            SRID=settings.SRID,
            API_SRID=settings.API_SRID,
        )

    @method_decorator(user_passes_test(lambda u: u.is_superuser))
    def dispatch(self, request, *args, **kwargs):
        return super().dispatch(request, *args, **kwargs)


def import_file(uploaded, parser, encoding, user_pk):
    destination_dir, destination_file = create_tmp_destination(uploaded.name)
    with open(destination_file, "wb+") as f:
        f.write(uploaded.file.read())
        if is_zipfile(uploaded.file):
            uploaded.file.seek(0)
            zfile = ZipFile(f)
            for name in zfile.namelist():
                zfile.extract(name, os.path.dirname(os.path.realpath(f.name)))
            filename = os.path.join(
                destination_dir, f"{os.path.basename(os.path.splitext(f.name)[0])}.shp"
            )
            if os.path.exists(filename):
                import_datas.delay(
                    name=parser.__name__,
                    filename=filename,
                    module=parser.__module__,
                    encoding=encoding,
                    user=user_pk,
                )
            return
    import_datas.delay(
        name=parser.__name__,
        filename=os.path.join(destination_dir, str(uploaded.name)),
        module=parser.__module__,
        encoding=encoding,
        user=user_pk,
    )


class ImportDatasetView(LoginRequiredMixin, FormView):
    """
    Gets the existing declared parsers for the current project.
    This view handles only the file-based import parsers.
    """

    template_name = "common/import_dataset.html"
    form_class = ImportDatasetFormWithFile

    def get_parsers(self):
        choices, choices_url, classes = discover_available_parsers(self.request)
        return choices, choices_url, classes

    def get_form(self, form_class=None):
        choices, choices_url, classes = self.get_parsers()
        if self.request.method == "POST" and "upload-file" in self.request.POST:
            return ImportDatasetFormWithFile(
                choices, self.request.POST, self.request.FILES, prefix="with-file"
            )
        return ImportDatasetFormWithFile(choices, prefix="with-file")

    def get_extra_forms(self):
        choices, choices_url, classes = self.get_parsers()
        choices_suricate = [("everything", _("Reports"))]
        if self.request.method == "POST" and "import-web" in self.request.POST:
            form_without_file = ImportDatasetForm(
                choices_url, self.request.POST, prefix="without-file"
            )
        else:
            form_without_file = ImportDatasetForm(choices_url, prefix="without-file")
        if self.request.method == "POST" and "import-suricate" in self.request.POST:
            form_suricate = ImportSuricateForm(choices_suricate, self.request.POST)
        else:
            form_suricate = ImportSuricateForm(choices_suricate)
        return form_without_file, form_suricate

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        choices, choices_url, classes = self.get_parsers()
        form_without_file, form_suricate = self.get_extra_forms()
        if choices:
            context["form"] = context.get("form", self.get_form())
        if choices_url:
            context["form_without_file"] = form_without_file
        if settings.SURICATE_WORKFLOW_ENABLED:
            context["form_suricate"] = form_suricate

        if self.request.method == "POST":
            if "import-web" in self.request.POST and choices_url:
                context["active_tab"] = "network"
            elif (
                "import-suricate" in self.request.POST
                and settings.SURICATE_WORKFLOW_ENABLED
            ):
                context["active_tab"] = "suricate"
            elif choices:
                context["active_tab"] = "file"
        if "active_tab" not in context:
            if choices:
                context["active_tab"] = "file"
            elif choices_url:
                context["active_tab"] = "network"
            elif settings.SURICATE_WORKFLOW_ENABLED:
                context["active_tab"] = "suricate"
        return context

    def form_valid(self, form):
        choices, choices_url, classes = self.get_parsers()
        context = {}
        uploaded = self.request.FILES["with-file-file"]
        parser = classes[int(form["parser"].value())]
        encoding = form.cleaned_data["encoding"]
        try:
            import_file(uploaded, parser, encoding, self.request.user.pk)
        except UnicodeDecodeError:
            context["encoding_error"] = True
        context.update(self.get_context_data(form=form))
        return self.render_to_response(context)

    def form_invalid(self, form):
        return self.render_to_response(self.get_context_data(form=form))

    def post(self, request, *args, **kwargs):
        choices, choices_url, classes = self.get_parsers()

        if "upload-file" in request.POST:
            form = self.get_form()
            if form.is_valid():
                return self.form_valid(form)
            else:
                return self.form_invalid(form)

        form_without_file, form_suricate = self.get_extra_forms()

        if "import-web" in request.POST:
            if form_without_file.is_valid():
                parser = classes[int(form_without_file["parser"].value())]
                import_datas_from_web.delay(
                    name=parser.__name__,
                    module=parser.__module__,
                    user=request.user.pk,
                )

        if "import-suricate" in request.POST:
            if form_suricate.is_valid() and settings.SURICATE_WORKFLOW_ENABLED:
                parser = SuricateParser()
                parser.get_statuses()
                parser.get_activities()
                parser.get_alerts(verbosity=1)

        return self.render_to_response(self.get_context_data())


@login_required
def import_update_json(request):
    results = []
    threshold = timezone.now() - timedelta(seconds=60)
    for task in TaskResult.objects.filter(date_done__gte=threshold).order_by(
        "date_done"
    ):
        json_results = json.loads(task.result)
        if json_results.get("name", "").startswith("geotrek.common"):
            results.append(
                {
                    "id": task.task_id,
                    "result": json_results or {"current": 0, "total": 0},
                    "status": task.status,
                }
            )
    i = celery_app.control.inspect(["celery@geotrek"])
    try:
        reserved = i.reserved()
    except redis.exceptions.ConnectionError:
        reserved = None
    tasks = [] if reserved is None else reversed(reserved["celery@geotrek"])
    for task in tasks:
        if task["name"].startswith("geotrek.common"):
            args = ast.literal_eval(task["args"])
            if task["name"].endswith("import-file"):
                filename = os.path.basename(args[1])
            else:
                filename = _("Import from web.")
            results.append(
                {
                    "id": task["id"],
                    "result": {
                        "parser": args[0],
                        "filename": filename,
                        "current": 0,
                        "total": 0,
                    },
                    "status": "PENDING",
                }
            )

    return HttpResponse(json.dumps(results), content_type="application/json")


class HDViewPointList(MapEntityList):
    queryset = common_models.HDViewPoint.objects.all()
    columns = ["id", "title"]


class HDViewPointFilter(MapEntityFilter):
    model = common_models.HDViewPoint
    filterset_class = HDViewPointFilterSet


class HDViewPointViewSet(GeotrekMapentityViewSet):
    model = common_models.HDViewPoint
    serializer_class = common_serializers.HDViewPointSerializer
    geojson_serializer_class = common_serializers.HDViewPointGeoJSONSerializer
    filterset_class = HDViewPointFilterSet
    mapentity_list_class = HDViewPointList
    vector_tiles_fields = ("id", "title")

    def get_queryset(self):
        qs = self.model.objects.all()
        if self.format_kwarg == "geojson":
            qs = qs.only("id", "title")
        return qs


class HDViewPointDetail(
    CompletenessMixin, mapentity_views.MapEntityDetail, LoginRequiredMixin
):
    model = common_models.HDViewPoint
    queryset = common_models.HDViewPoint.objects.all().select_related(
        "content_type", "license"
    )

    def get_context_data(self, *args, **kwargs):
        context = super().get_context_data(*args, **kwargs)
        context["can_edit"] = self.get_object().content_object.same_structure(
            self.request.user
        )
        return context


class HDViewPointCreate(mapentity_views.MapEntityCreate, LoginRequiredMixin):
    model = common_models.HDViewPoint
    form_class = HDViewPointForm

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["content_type"] = self.request.GET.get("content_type")
        kwargs["object_id"] = self.request.GET.get("object_id")
        return kwargs


class HDViewPointUpdate(mapentity_views.MapEntityUpdate, LoginRequiredMixin):
    queryset = common_models.HDViewPoint.objects.all()
    form_class = HDViewPointForm


class HDViewPointDelete(mapentity_views.MapEntityDelete, LoginRequiredMixin):
    model = common_models.HDViewPoint

    def get_success_url(self):
        return self.get_object().content_object.get_detail_url()


class HDViewPointAnnotate(UpdateView, LoginRequiredMixin):
    model = common_models.HDViewPoint
    form_class = HDViewPointAnnotationForm
    template_name_suffix = "_annotation_form"


class TiledHDViewPointViewSet(
    mixins.ListModelMixin, viewsets.GenericViewSet, LargeImageFileDetailMixin
):
    def __init__(self, **kwargs):
        # Initial value is r'(^[^.]*|\.(yml|yaml|json|png|svs))$ which prevents from processing PNGs
        config.setConfig(
            "source_vips_ignored_names", r"(^[^.]*|\.(yml|yaml|json|svs))$"
        )
        super().__init__(**kwargs)

    queryset = common_models.HDViewPoint.objects.all()
    serializer_class = common_serializers.HDViewPointAPISerializer
    permission_classes = [RelatedPublishedPermission]
    # for `django-large-image`: the name of the image FileField on your model
    FILE_FIELD_NAME = "picture"


@login_required
def last_list(request):
    last = request.session.get("last_list")  # set in MapEntityList
    for entity in registry.entities:
        if reverse(entity.url_list) == last and request.user.has_perm(
            entity.model.get_permission_codename("list")
        ):
            return redirect(entity.url_list)
    for entity in registry.entities:
        if entity.menu and request.user.has_perm(
            entity.model.get_permission_codename("list")
        ):
            return redirect(entity.url_list)
    return redirect("trekking:trek_list")


class ServeAttachmentAccessibility(View):
    def get(self, request, *args, **kwargs):
        """
        Serve media/ for authorized users only, since it can contain sensitive
        information (uploaded documents)
        """
        path = kwargs["path"]
        original_path = re.sub(
            settings.MAPENTITY_CONFIG["REGEX_PATH_ATTACHMENTS"],
            "",
            path,
            count=1,
            flags=re.IGNORECASE,
        )
        if not common_models.AccessibilityAttachment.objects.filter(
            attachment_accessibility_file=original_path
        ):
            msg = "No attachments for accessibility matches the given query."
            raise Http404(msg)

        attachments = common_models.AccessibilityAttachment.objects.filter(
            attachment_accessibility_file=original_path
        )
        obj = attachments.first().content_object
        if not hasattr(obj._meta.model, "attachments_accessibility"):
            raise Http404
        if not obj.is_public():
            if not request.user.is_authenticated:
                raise PermissionDenied
            if not request.user.has_perm(
                settings_paperclip.get_attachment_permission("read_attachment")
            ):
                raise PermissionDenied
            if not request.user.has_perm(
                f"{obj._meta.app_label}.read_{obj._meta.model_name}"
            ):
                raise PermissionDenied

        content_type, encoding = mimetypes.guess_type(path)

        if settings.DEBUG:
            response = static.serve(request, path, settings.MEDIA_ROOT)
        else:
            response = HttpResponse()
            response[settings.MAPENTITY_CONFIG["SENDFILE_HTTP_HEADER"]] = os.path.join(
                settings.MEDIA_URL_SECURE, path
            )
        response["Content-Type"] = content_type or "application/octet-stream"
        if app_settings["SERVE_MEDIA_AS_ATTACHMENT"]:
            response["Content-Disposition"] = (
                f"attachment; filename={os.path.basename(path)}"
            )
        return response


@require_POST
@permission_required(
    settings_paperclip.get_attachment_permission("add_attachment"), raise_exception=True
)
def add_attachment_accessibility(
    request,
    app_label,
    model_name,
    pk,
    attachment_form=AttachmentAccessibilityForm,
    extra_context=None,
):
    model = apps.get_model(app_label, model_name)
    obj = get_object_or_404(model, pk=pk)
    if obj.same_structure(request.user):
        form = attachment_form(request, request.POST, request.FILES, object=obj)
        return _handle_attachment_form(
            request,
            obj,
            form,
            _("Add attachment %s"),
            _("Your attachment was uploaded."),
            extra_context,
        )
    else:
        error_msg = _(
            "You are not allowed to modify attachments on this object, this object is not from the same structure."
        )
        messages.error(request, error_msg)
    return HttpResponseRedirect(f"{obj.get_detail_url()}")


@require_http_methods(["GET", "POST"])
@permission_required(
    settings_paperclip.get_attachment_permission("change_attachment"),
    raise_exception=True,
)
def update_attachment_accessibility(
    request,
    attachment_pk,
    attachment_form=AttachmentAccessibilityForm,
    extra_context=None,
):
    attachment = get_object_or_404(
        common_models.AccessibilityAttachment, pk=attachment_pk
    )
    obj = attachment.content_object
    if obj.same_structure(request.user):
        if request.method == "POST":
            form = attachment_form(
                request, request.POST, request.FILES, instance=attachment, object=obj
            )
        else:
            form = attachment_form(request, instance=attachment, object=obj)
        return _handle_attachment_form(
            request,
            obj,
            form,
            _("Update attachment %s"),
            _("Your attachment was updated."),
            extra_context,
        )
    else:
        error_msg = _(
            "You are not allowed to modify attachments on this object, this object is not from the same structure."
        )
        messages.error(request, error_msg)
    return HttpResponseRedirect(f"{obj.get_detail_url()}")


@permission_required(
    settings_paperclip.get_attachment_permission("delete_attachment"),
    raise_exception=True,
)
def delete_attachment_accessibility(request, attachment_pk):
    g = get_object_or_404(common_models.AccessibilityAttachment, pk=attachment_pk)
    obj = g.content_object
    can_delete = (
        request.user.has_perm(
            settings_paperclip.get_attachment_permission("delete_attachment_others")
        )
        or request.user == g.creator
    ) and obj.same_structure(request.user)
    if can_delete:
        g.delete()
        if settings_paperclip.PAPERCLIP_ACTION_HISTORY_ENABLED:
            LogEntry.objects.log_action(
                user_id=request.user.pk,
                content_type_id=g.content_type.id,
                object_id=g.object_id,
                object_repr=force_str(obj),
                action_flag=CHANGE,
                change_message=_("Remove attachment %s") % g.title,
            )
        messages.success(request, _("Your attachment was deleted."))
    else:
        error_msg = _("You are not allowed to delete this attachment.")
        messages.error(request, error_msg)
    return HttpResponseRedirect(f"{obj.get_detail_url()}?tab=attachments")


class ConfigView(APIView):
    """GTAM Configuration endpoint that gives information on: the user, default language, map, ..."""

    authentication_classes = [JWTAuthentication]
    permission_classes = [permissions.IsAuthenticated]

    models = [
        ("signage", "signage"),
        ("infrastructure", "infrastructure"),
        ("maintenance", "intervention"),
        ("feedback", "report"),
        ("common", "attachment"),
    ]

    map_permissions = {
        "add": "create",
        "change": "update",
        "change_geom": "update_geom",
        "delete": "delete",
        "read": "read",
    }

    pmtiles_folder = pathlib.Path(os.path.join(settings.MEDIA_ROOT, "pmtiles"))

    def get_model_permissions(self, user, model):
        app_label, model_name = model

        permissions = Permission.objects.filter(
            content_type__app_label=app_label,
            content_type__model=model_name,
        )

        result = {}
        for perm in permissions:
            action = perm.codename.replace(f"_{model_name}", "")
            if action in self.map_permissions:
                mapped_action = self.map_permissions[action]
                result[mapped_action] = user.has_perm(f"{app_label}.{perm.codename}")

        return result

    def get_all_permissions(self, user):
        permissions = {}
        for model in self.models:
            permissions[model[1]] = self.get_model_permissions(user, model)
        permissions["is_superuser"] = user.is_superuser
        permissions["can_bypass_structure"] = user.has_perm(
            "authent.can_bypass_structure"
        )
        return permissions

    def get_hidden_form_fields(self):
        return {
            model: settings.HIDDEN_FORM_FIELDS.get(model, [])
            for app, model in self.models
            if app != "common"
        }

    def get(self, request, *args, **kwargs):
        user = request.user

        data = {
            "settings": {
                "intervalSyncInHours": {
                    "data": settings.GTAM_CONFIG["DATA_INTERVAL_SYNC"],
                    "references": settings.GTAM_CONFIG["REFERENCES_INTERVAL_SYNC"],
                },
                "map": {
                    "layers": {
                        "online": get_map_base_layers(request),
                        "offline": get_pmtiles(request),
                    },
                    "localOptions": {
                        "bounds": api_bbox(
                            settings.SPATIAL_EXTENT,
                            settings.SRID,
                            settings.VIEWPORT_MARGIN,
                        ),
                    },
                },
                "appOptions": {
                    "minZoom": settings.GTAM_CONFIG["SYNC_MAP_MIN_ZOOM"],
                },
            },
            "user": {
                "attachedStructure": {
                    "id": user.profile.structure_id,
                    "label": user.profile.structure.name,
                },
                "email": user.email,
                "firstName": user.first_name,
                "lastName": user.last_name,
                "permissions": self.get_all_permissions(user),
                "userName": user.username,
            },
            "forms": {"hiddenFields": self.get_hidden_form_fields()},
        }
        return response.Response(data)


class CommonReferences(ReferencesMixin):
    serializers = [
        common_serializers.StructureGTAMSerializer,
        common_serializers.OrganismGTAMSerializer,
        common_serializers.AccessMeanGTAMSerializer,
        common_serializers.FileTypeSerializer,
        common_serializers.LicenseSerializer,
    ]

    def get_reference(self, model, serializer):
        user = self.request.user
        if user.is_superuser or user.has_perm("authent.can_bypass_structure"):
            qs = model.objects.all().order_by("id")
        elif serializer == common_serializers.StructureGTAMSerializer:
            qs = model.objects.filter(pk=user.profile.structure.id)
        elif not hasattr(model, "structure"):
            qs = model.objects.all().order_by("id")
        else:
            structure = user.profile.structure
            qs = model.objects.filter(
                Q(structure=structure) | Q(structure__isnull=True)
            ).order_by("id")

        data = serializer(qs, many=True).data
        return data


home = last_list
