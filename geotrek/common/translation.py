from modeltranslation.translator import TranslationOptions, translator

from geotrek.common.models import (
    AnnotationCategory,
    HDViewPoint,
    Label,
    PracticeCategory,
    TargetPortal,
    Theme,
)


class ThemeTO(TranslationOptions):
    fields = ("label",)


class AnnotationCategoryTO(TranslationOptions):
    fields = ("label",)


class TargetPortalTO(TranslationOptions):
    fields = ("title", "description")


class LabelTO(TranslationOptions):
    fields = ("name", "advice")


class HDViewPointTO(TranslationOptions):
    fields = ("title", "legend")


class PracticeCategoryTO(TranslationOptions):
    fields = ("name",)


translator.register(Theme, ThemeTO)
translator.register(TargetPortal, TargetPortalTO)
translator.register(Label, LabelTO)
translator.register(AnnotationCategory, AnnotationCategoryTO)
translator.register(HDViewPoint, HDViewPointTO)
translator.register(PracticeCategory, PracticeCategoryTO)
