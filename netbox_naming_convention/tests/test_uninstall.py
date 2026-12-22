"""The documented uninstall, with data in NetBox's own tables."""
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from core.models import ObjectType
from extras.models import JournalEntry, Tag
from users.models import ObjectPermission

from ..models import NamingRule
from .utils import NetBoxData


class UninstallTests(NetBoxData, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.make_netbox()
        cls.switches = cls.rule(roles=[cls.switch])
        cls.switches.tags.add(cls.lab)
        JournalEntry.objects.create(assigned_object=cls.switches, comments='Checked')
        cls.permission = ObjectPermission.objects.create(name='Rules', actions=['view'])
        cls.permission.object_types.add(ObjectType.objects.get_for_model(NamingRule))

    def run_command(self, *args):
        call_command('prepare_naming_uninstall', *args, stdout=StringIO())

    def test_dry_run_removes_nothing(self):
        self.run_command('--dry-run')
        self.assertTrue(JournalEntry.objects.exists())
        self.assertTrue(ObjectPermission.objects.filter(pk=self.permission.pk).exists())

    def test_removes_what_points_at_the_plugin(self):
        named = self.device(rack=self.ab8)
        self.run_command('--noinput')
        self.assertFalse(JournalEntry.objects.exists())
        self.assertFalse(self.switches.tags.exists())
        self.assertFalse(ObjectPermission.objects.filter(pk=self.permission.pk).exists())
        # Tags and named objects stay.
        self.assertTrue(Tag.objects.filter(pk=self.lab.pk).exists())
        named.refresh_from_db()
        self.assertTrue(named.name)
