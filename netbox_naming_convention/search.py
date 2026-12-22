"""Global search. Rules from before this index are added by `manage.py reindex netbox_naming_convention`."""
from netbox.search import SearchIndex

from .models import NamingRule


class NamingRuleIndex(SearchIndex):
    model = NamingRule
    fields = (
        ('name', 100),
        ('template', 300),
        ('description', 500),
        ('comments', 5000),
    )
    display_attrs = ('object_type', 'template', 'description')


indexes = [NamingRuleIndex]
