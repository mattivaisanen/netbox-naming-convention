"""
Plugin settings: PLUGINS_CONFIG['netbox_naming_convention'], with defaults
from NamingConventionConfig.default_settings.
"""
from django.core.checks import Warning, register

from netbox.plugins.utils import get_plugin_config

PLUGIN = 'netbox_naming_convention'


def get_setting(key):
    return get_plugin_config(PLUGIN, key)


@register()
def check_settings(app_configs, **kwargs):
    """Warns about wrong values. Runs with manage.py commands such as migrate; no database queries."""
    problems = []
    if not isinstance(get_setting('device_form'), bool):
        problems.append(Warning('device_form must be True or False.', id=f'{PLUGIN}.W001'))
    if not isinstance(get_setting('exclude_tag'), (str, type(None))):
        problems.append(Warning(
            'exclude_tag must be the slug of a tag, or None. Until it is corrected, no objects are excluded.',
            id=f'{PLUGIN}.W002',
        ))
    return problems
