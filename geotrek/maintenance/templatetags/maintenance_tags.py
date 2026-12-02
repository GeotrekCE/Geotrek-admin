from django import template

register = template.Library()


@register.simple_tag
def projects_from_interventions(interventions):
    if not interventions:
        return []
    projects = {}
    for intervention in interventions:
        project = getattr(intervention, "project", None)
        if project is not None and not project.deleted:
            projects[project.pk] = project
    return sorted(projects.values(), key=lambda p: (-(p.begin_year or 0), p.name or ""))
