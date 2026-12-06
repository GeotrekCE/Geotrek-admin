#
# Django Development
# ..........................

import os
import sys

# Makemessages uses Locale_paths's settings to get the list of translations to do.
# We change 'var/extra_locale' to 'geotrek/locale'

if 'makemessages' in sys.argv:
    LOCALE_PATHS = (os.path.join(PROJECT_DIR, 'locale'),)

DEBUG = True

EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'

#
# Developper additions
# ..........................

INSTALLED_APPS += (
    'django_extensions',
    'debug_toolbar',
    'drf_yasg',
)

INTERNAL_IPS = type('c', (), {'__contains__': lambda *a: True})()


def show_toolbar(request):
    from debug_toolbar.middleware import show_toolbar as default_show_toolbar

    if 'auth_token' in request.GET:
        return False
    if '/mvt/' in request.path or request.path.endswith(('/tilejson', '/filter_infos.json')):
        return False
    return default_show_toolbar(request)


DEBUG_TOOLBAR_CONFIG = {
    'SHOW_TOOLBAR_CALLBACK': show_toolbar,
}

ALLOWED_HOSTS = ['*']

MIDDLEWARE = (
    'django.middleware.gzip.GZipMiddleware',
    *MIDDLEWARE,
    'debug_toolbar.middleware.DebugToolbarMiddleware',
)

LOGGING['loggers']['']['level'] = 'DEBUG'
LOGGING['handlers']['console']['level'] = 'INFO'

CACHES['default']['BACKEND'] = 'django.core.cache.backends.locmem.LocMemCache'
