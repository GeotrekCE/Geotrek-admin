from django.conf import settings
from mapentity.registry import MapEntityOptions


class LandEdgeIconsOptions(MapEntityOptions):
    """
    Overwrite options for LandEdgeIcons module
    """

    def __init__(self, model):
        super().__init__(model)
        self.icon = "images/landedge.png"
        self.icon_small = "images/landedge-16.png"
        self.icon_big = "images/landedge-96.png"


class StatusOptions(LandEdgeIconsOptions):
    """
    Overwrite options for Statuses module to redirect to LandEdge objects
    """

    menu = settings.LANDEDGE_MODEL_ENABLED
    layer = False

    def __init__(self, model):
        super().__init__(model)
        self.url_list = "land:landedge_list"
        self.url_add = "land:landedge_add"


class PhysicalEdgeOptions(LandEdgeIconsOptions):
    menu = False
    layer = True


class LandEdgeOptions(LandEdgeIconsOptions):
    menu = False
    layer = True


class CirculationEdgeOptions(LandEdgeIconsOptions):
    menu = False
    layer = True


class CompetenceEdgeOptions(LandEdgeIconsOptions):
    menu = False
    layer = True


class WorkManagementEdgeOptions(LandEdgeIconsOptions):
    menu = False
    layer = True


class SignageManagementEdgeOptions(LandEdgeIconsOptions):
    menu = False
    layer = True
