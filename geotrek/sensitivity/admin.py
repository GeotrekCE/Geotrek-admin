from django.conf import settings
from django.contrib import admin

from geotrek.common.mixins.actions import MergeActionMixin
from geotrek.sensitivity.models import Rule, Species, SportPractice

if "modeltranslation" in settings.INSTALLED_APPS:
    from modeltranslation.admin import TabbedTranslationAdmin
else:
    from django.contrib.admin import ModelAdmin as TabbedTranslationAdmin


@admin.register(Rule)
class RuleAdmin(MergeActionMixin, TabbedTranslationAdmin):
    merge_field = "name"
    list_display = (
        "name",
        "code",
    )
    search_fields = (
        "name",
        "code",
    )


@admin.register(SportPractice)
class SportPracticeAdmin(MergeActionMixin, TabbedTranslationAdmin):
    merge_field = "name"


@admin.register(Species)
class SpeciesAdmin(MergeActionMixin, TabbedTranslationAdmin):
    merge_field = "name"

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .filter(category=Species.CategoryChoices.SPECIES)
        )
