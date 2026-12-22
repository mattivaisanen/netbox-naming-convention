"""Web pages: rules, the device form helper, CSV import."""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from core.models import ObjectChange, ObjectType
from dcim.choices import DeviceStatusChoices
from dcim.models import Device
from extras.models import Tag
from netbox.search.backends import search_backend
from users.models import ObjectPermission

from .. import reference, template
from ..kinds import KINDS
from ..models import AssignedName, NamingRule, ReservedName
from .utils import NetBoxData

URL = 'plugins:netbox_naming_convention:'


@override_settings(LOGIN_REQUIRED=True, EXEMPT_VIEW_PERMISSIONS=['*'])
class ViewTests(NetBoxData, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.make_netbox()
        cls.switches = cls.rule(roles=[cls.switch], sites=[cls.elmton], name='Elmton switches')
        cls.user = get_user_model().objects.create(username='admin', is_superuser=True)

    def setUp(self):
        self.client.force_login(self.user)

    def test_rule_pages(self):
        self.device(rack=self.ab8)
        Device.objects.create(name='old-switch', site=self.elmton, role=self.access, device_type=self.x100,
                              rack=self.ab8)
        self.assertEqual(self.client.get(reverse(URL + 'namingrule_list')).status_code, 200)
        page = self.client.get(self.switches.get_absolute_url())
        self.assertContains(page, 'EXELSWI002_AB8')  # next name of the series
        # With gap filling the listed object's own number is still in use.
        self.switches.fill_gaps = True
        self.switches.save()
        page = self.client.get(self.switches.get_absolute_url())
        self.assertEqual(page.context['series'][0]['next'], 'EXELSWI002_AB8')
        self.assertContains(page, 'old-switch')  # does not follow the rule
        self.assertEqual(self.client.get(reverse(URL + 'namingrule_add')).status_code, 200)

    def test_folded_settings_open_when_changed(self):
        """A new rule of any kind starts folded; a section with a changed setting is open."""
        url = reverse(URL + 'namingrule_add')
        for query, expected in (
            ({}, [False, False, False]), ({'object_type': 'rack'}, [False, False, False]),
            ({'priority': 5}, [False, False, True]),
        ):
            with self.subTest(query=query):
                form = self.client.get(url, query).context['form']
                self.assertEqual([opened for _fieldset, folded, opened in form.sections if folded], expected)

    def test_rule_list_has_no_buttons_without_a_page(self):
        page = self.client.get(reverse(URL + 'namingrule_list'))
        self.assertNotContains(page, 'action="None"')
        self.assertNotContains(page, 'href="None"')
        self.assertContains(page, reverse(URL + 'namingrule_add'))
        self.assertContains(page, reverse(URL + 'namingrule_bulk_delete'))

    def test_rule_page_lists_only_objects_the_user_may_view(self):
        Device.objects.create(name='hidden-switch', site=self.elmton, role=self.access, device_type=self.x100)
        user = get_user_model().objects.create(username='rules-only')
        permission = ObjectPermission.objects.create(name='View rules', actions=['view'])
        permission.object_types.add(ObjectType.objects.get_for_model(NamingRule))
        permission.users.add(user)
        self.client.force_login(user)
        with override_settings(EXEMPT_VIEW_PERMISSIONS=[]):
            page = self.client.get(self.switches.get_absolute_url())
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, 'hidden-switch')

    def test_rule_form(self):
        response = self.client.post(reverse(URL + 'namingrule_add'), {
            'name': 'Printers', 'template': 'EXELPRN{n}', 'priority': 100, 'enabled': 'on',
            'number_source': 'sequence', 'number_digits': 3, 'number_first': 1, 'number_scope': 'shared',
            'enforcement': 'warn', 'tag_match': 'all',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'must have at least one role')
        response = self.client.post(reverse(URL + 'namingrule_add'), {
            'name': 'Printers', 'template': 'EXELPRN{n}', 'priority': 100, 'enabled': 'on',
            'roles': [self.printer.pk], 'number_source': 'sequence', 'number_digits': 3, 'number_first': 1,
            'number_scope': 'shared', 'enforcement': 'warn', 'tag_match': 'all',
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(NamingRule.objects.filter(name='Printers').exists())

    def test_device_form_has_the_helper(self):
        page = self.client.get(reverse('dcim:device_add'))
        self.assertContains(page, "var MODE = 'add'")
        device = self.device(rack=self.ab8)
        page = self.client.get(reverse('dcim:device_edit', args=[device.pk]))
        self.assertContains(page, "var MODE = 'edit'")
        self.assertNotContains(self.client.get(reverse('dcim:site_add')), 'var MODE')

    def test_vm_form_helper_survives_the_form_being_redrawn(self):
        # Choosing a VM type redraws the form's fields through HTMX; the
        # helper must find the new name field (checked in a browser too).
        self.rule(object_type='virtualmachine', template='VM{n}', name='VMs')
        page = self.client.get(reverse('virtualization:virtualmachine_add'))
        self.assertContains(page, "var TYPE = 'virtualmachine'")
        self.assertContains(page, "addEventListener('htmx:afterSettle'")

    def test_device_form_helper_can_be_turned_off(self):
        plugins_config = {**settings.PLUGINS_CONFIG, 'netbox_naming_convention': {
            **settings.PLUGINS_CONFIG.get('netbox_naming_convention', {}), 'device_form': False,
        }}
        with override_settings(PLUGINS_CONFIG=plugins_config):
            self.assertNotContains(self.client.get(reverse('dcim:device_add')), 'var MODE')

    def test_device_form_without_name(self):
        response = self.client.post(reverse('dcim:device_add'), {
            'site': self.elmton.pk, 'role': self.access.pk, 'device_type': self.x100.pk, 'rack': self.ab8.pk,
            'status': DeviceStatusChoices.STATUS_ACTIVE, 'airflow': '', 'face': '',
        })
        self.assertEqual(response.status_code, 302, response.content[:3000])
        self.assertEqual(Device.objects.get().name, 'EXELSWI001_AB8')

    def test_device_form_with_the_rules_name_takes_a_free_number(self):
        # The form showed EXELSWI001_AB8, but someone saved that number meanwhile.
        self.device(rack=self.ab8)
        response = self.client.post(reverse('dcim:device_add'), {
            'name': 'EXELSWI001_AB8', '_naming_auto': '1',
            'site': self.elmton.pk, 'role': self.access.pk, 'device_type': self.x100.pk, 'rack': self.ab8.pk,
            'status': DeviceStatusChoices.STATUS_ACTIVE,
        })
        self.assertEqual(response.status_code, 302, response.content[:3000])
        self.assertTrue(Device.objects.filter(name='EXELSWI002_AB8').exists())

    def test_device_form_typed_name_is_kept(self):
        response = self.client.post(reverse('dcim:device_add'), {
            'name': 'my-switch', 'site': self.elmton.pk, 'role': self.access.pk, 'device_type': self.x100.pk,
            'rack': self.ab8.pk, 'status': DeviceStatusChoices.STATUS_ACTIVE,
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Device.objects.filter(name='my-switch').exists())

    def test_csv_import_without_names(self):
        csv = 'site,role,device_type,manufacturer,rack,status\n' + '\n'.join(
            f'Elmton,Access,X100-48P,Acme,{rack},active' for rack in ('AB8', 'AB9')
        )
        response = self.client.post(reverse('dcim:device_bulk_import'), {'data': csv, 'format': 'csv',
                                                                         'csv_delimiter': ','})
        self.assertEqual(response.status_code, 302, response.content[:3000])
        self.assertEqual(sorted(Device.objects.values_list('name', flat=True)),
                         ['EXELSWI001_AB8', 'EXELSWI002_AB9'])

    def test_rule_form_shows_the_fields_of_its_number_source(self):
        url = reverse(URL + 'namingrule_add')
        page = self.client.get(url)
        self.assertContains(page, 'id="id_number_first"')
        self.assertContains(page, 'id="id_fill_gaps"')
        self.assertNotContains(page, 'id="id_ip_pattern"')
        self.assertContains(page, 'hx-get')  # number source redraws the form
        self.assertContains(page, reverse(URL + 'reference'))  # template help links the reference
        page = self.client.get(url, {'number_source': 'ip'}, headers={'HX-Request': 'true'})
        self.assertContains(page, 'id="id_ip_pattern"')
        self.assertContains(page, 'id="id_number_digits"')
        self.assertNotContains(page, 'id="id_number_first"')
        self.assertNotContains(page, 'id="id_skip_numbers"')
        self.assertNotContains(page, 'id="id_fill_gaps"')

    def test_changing_what_a_rule_names_drops_conditions_it_has_no_use_for(self):
        response = self.client.post(reverse(URL + 'namingrule_edit', args=[self.switches.pk]), {
            'name': 'Elmton racks', 'template': 'R{n}', 'priority': 100, 'enabled': 'on',
            'object_type': 'rack', 'sites': [self.elmton.pk], 'number_source': 'sequence', 'number_digits': 2,
            'number_first': 1, 'number_scope': 'shared', 'enforcement': 'warn', 'tag_match': 'all',
            'required_values': ['site'],
        })
        self.assertEqual(response.status_code, 302, response.content[:3000])
        self.assertFalse(self.switches.roles.exists())  # racks have no device roles
        self.assertEqual(list(self.switches.sites.all()), [self.elmton])

    def test_reserve_names_from_the_rule_page(self):
        url = reverse(URL + 'namingrule_reserve', args=[self.switches.pk])
        page = self.client.get(url)
        self.assertContains(page, 'id="id_rack"')
        response = self.client.post(url, {'count': 2, 'site': self.elmton.pk, 'role': self.access.pk,
                                          'rack': self.ab8.pk})
        self.assertEqual(response.status_code, 302, response.content[:3000])
        page = self.client.get(self.switches.get_absolute_url())
        self.assertContains(page, 'EXELSWI001_AB8')
        self.assertContains(page, 'EXELSWI002_AB8')
        first = self.switches.reserved_names.first()
        self.client.post(reverse(URL + 'namingrule_unreserve', args=[self.switches.pk]), {'pk': [first.pk]})
        self.assertEqual(list(self.switches.reserved_names.values_list('name', flat=True)), ['EXELSWI002_AB8'])

    def test_ip_rule_form_saves_without_the_sequence_fields(self):
        response = self.client.post(reverse(URL + 'namingrule_add'), {
            'name': 'By IP', 'template': 'sw{n}', 'priority': 100, 'enabled': 'on', 'roles': [self.router.pk],
            'number_source': 'ip', 'ip_pattern': '*.*.*.N', 'number_digits': 3, 'number_scope': 'shared',
            'enforcement': 'warn', 'tag_match': 'all',
        })
        self.assertEqual(response.status_code, 302, response.content[:3000])
        self.assertEqual(NamingRule.objects.get(name='By IP').ip_pattern, '*.*.*.N')

    def test_reference_page(self):
        page = self.client.get(reverse(URL + 'reference'))
        self.assertEqual(page.status_code, 200)
        for name, _text, _example in reference.FILTERS:
            self.assertContains(page, name)
        self.assertContains(self.client.get(reverse(URL + 'reference'), {'object_type': 'rack'}), '{rack.facility_id}')

    def test_reference_lists_every_root_and_filter(self):
        listed = {name.split(':')[0] for name, _text, _example in reference.FILTERS}
        self.assertEqual(listed, set(template.FILTERS))
        for key, kind in KINDS.items():
            for root in kind.roots:
                examples = [example for example, _text in reference.VALUES[key]]
                self.assertTrue(any(example.startswith('{' + root + '.') for example in examples), (key, root))

    def test_device_form_helper_locks_names_that_follow_the_rule(self):
        page = self.client.get(reverse('dcim:device_add'))
        self.assertContains(page, "var LOCKED = 'yes'")
        named = self.device(rack=self.ab8)
        page = self.client.get(reverse('dcim:device_edit', args=[named.pk]))
        self.assertContains(page, "var LOCKED = 'yes'")
        typed = self.device(name='my-switch', rack=self.ab8)
        page = self.client.get(reverse('dcim:device_edit', args=[typed.pk]))
        self.assertContains(page, "var LOCKED = ''")

    def test_device_form_helper_needs_a_rule(self):
        NamingRule.objects.update(enabled=False)
        self.assertNotContains(self.client.get(reverse('dcim:device_add')), 'var MODE')

    def test_name_from_the_rule_is_recorded(self):
        response = self.client.post(reverse('dcim:device_add'), {
            'site': self.elmton.pk, 'role': self.access.pk, 'device_type': self.x100.pk, 'rack': self.ab8.pk,
            'status': DeviceStatusChoices.STATUS_ACTIVE, 'changelog_message': 'New switch',
        })
        self.assertEqual(response.status_code, 302, response.content[:3000])
        device = Device.objects.get()
        change = ObjectChange.objects.get(changed_object_id=device.pk, action='create')
        self.assertEqual(change.message, 'New switch | Name from naming rule "Elmton switches"')
        assigned = AssignedName.of(device).get()
        self.assertEqual((assigned.name, assigned.how, assigned.rule), ('EXELSWI001_AB8', 'auto', self.switches))

    def test_typed_name_is_not_recorded(self):
        self.client.post(reverse('dcim:device_add'), {
            'name': 'my-switch', 'site': self.elmton.pk, 'role': self.access.pk, 'device_type': self.x100.pk,
            'rack': self.ab8.pk, 'status': DeviceStatusChoices.STATUS_ACTIVE,
        })
        device = Device.objects.get()
        self.assertFalse(AssignedName.objects.exists())
        self.assertEqual(ObjectChange.objects.get(changed_object_id=device.pk, action='create').message, '')

    def test_suggest_again_is_recorded(self):
        device = self.device(rack=self.ab8)
        form = {'site': self.elmton.pk, 'role': self.access.pk, 'device_type': self.x100.pk, 'rack': self.ab9.pk,
                'status': DeviceStatusChoices.STATUS_ACTIVE}
        # A name typed by hand that happens to differ from the suggestion: not recorded.
        self.client.post(reverse('dcim:device_edit', args=[device.pk]), {
            **form, 'name': 'EXELSWI005_AB9', '_naming_suggested': 'EXELSWI001_AB9',
        })
        self.assertFalse(AssignedName.objects.filter(name='EXELSWI005_AB9').exists())
        device.rack = self.ab8
        device.name = 'EXELSWI001_AB8'
        device.save()
        response = self.client.post(reverse('dcim:device_edit', args=[device.pk]), {
            **form, 'name': 'EXELSWI001_AB9', '_naming_suggested': 'EXELSWI001_AB9',
        })
        self.assertEqual(response.status_code, 302, response.content[:3000])
        device.refresh_from_db()
        self.assertEqual(device.name, 'EXELSWI001_AB9')
        self.assertEqual(AssignedName.of(device).get(name='EXELSWI001_AB9').how, 'suggested')
        change = ObjectChange.objects.filter(changed_object_id=device.pk, action='update').latest('time')
        self.assertEqual(change.message, 'Name suggested by naming rule "Elmton switches"')

    def test_rename_devices_to_the_rule(self):
        one = self.device(name='old-1', rack=self.ab8)
        two = self.device(name='old-2', rack=self.ab9)
        page = self.client.get(self.switches.get_absolute_url())
        self.assertContains(page, reverse(URL + 'namingrule_rename', args=[self.switches.pk]))
        self.assertContains(page, f'name="pk" value="{one.pk}"')  # the objects can be ticked
        page = self.client.post(reverse(URL + 'namingrule_rename', args=[self.switches.pk]),
                                {'pk': [one.pk, two.pk]})
        self.assertEqual(page.status_code, 200)
        data = page.context['data']
        self.assertEqual(data, f'id,name\n{one.pk},EXELSWI001_AB8\n{two.pk},EXELSWI002_AB9\n')
        # The confirm button sends it to NetBox's device import.
        response = self.client.post(reverse('dcim:device_bulk_import'), {
            'data': data, 'format': 'csv', 'csv_delimiter': ',', 'import_method': 'direct', '_naming_rename': '1',
        })
        self.assertEqual(response.status_code, 302, response.content[:3000])
        one.refresh_from_db()
        two.refresh_from_db()
        self.assertEqual((one.name, two.name), ('EXELSWI001_AB8', 'EXELSWI002_AB9'))
        self.assertEqual(AssignedName.of(one).get().how, 'suggested')

    def test_naming_report(self):
        follows = self.device(rack=self.ab8)
        drifted = self.device(name='old-1', rack=self.ab9)
        # Made before the rule (bulk_create skips the plugin's save hooks).
        unnamed, = Device.objects.bulk_create([self.device(rack=self.ab8, save=False)])
        router = self.device(name='r1', role=self.router)
        excluded = Tag.objects.create(name='Naming excluded', slug='naming-excluded')
        self.device(name='legacy-sw', rack=self.ab8, tags=[excluded])
        url = reverse(URL + 'report')
        page = self.client.get(url)
        report = page.context['report']
        self.assertEqual(report.counts, {'follows': 1, 'drifted': 1, 'unnamed': 1, 'no_rule': 1, 'excluded': 1})
        self.assertEqual([(entry.rule, entry.count, entry.drifted) for entry in report.rules],
                         [(self.switches, 3, 2)])
        self.assertEqual([obj.pk for obj in report.shown], [drifted.pk])
        self.assertContains(page, 'EXELSWI002_AB9')
        self.assertContains(page, f'name="pk" value="{drifted.pk}"')
        page = self.client.get(url, {'show': 'no_rule'})
        self.assertEqual([obj.pk for obj in page.context['report'].shown], [router.pk])
        self.assertNotContains(page, 'Rename Selected')
        # Ticked objects are renamed by their own rules; one without a rule is left alone.
        page = self.client.post(reverse(URL + 'report_rename') + '?object_type=device',
                                {'pk': [drifted.pk, unnamed.pk, router.pk, follows.pk]})
        self.assertEqual(page.context['data'], f'id,name\n{drifted.pk},EXELSWI002_AB9\n{unnamed.pk},EXELSWI003_AB8\n')
        self.assertEqual([obj for obj, _reason in page.context['skipped']], [router])
        # Racks have their own tab.
        page = self.client.get(url, {'object_type': 'rack'})
        self.assertEqual(page.context['report'].counts['no_rule'], 2)

    def test_exclude_from_the_report(self):
        drifted = self.device(name='old-1', rack=self.ab9)
        url = reverse(URL + 'report')
        self.assertContains(self.client.get(url), 'Create tag')  # the tag doesn't exist yet
        excluded = Tag.objects.create(name='Naming excluded', slug='naming-excluded')
        page = self.client.get(url)
        self.assertEqual(page.context['exclude_url'], reverse('dcim:device_bulk_edit'))
        # NetBox's bulk edit page asks first, then adds the tag.
        form = {'pk': [drifted.pk], 'add_tags': [excluded.pk], 'return_url': url}
        self.assertContains(self.client.post(page.context['exclude_url'], form), 'old-1')
        self.assertFalse(drifted.tags.exists())
        self.client.post(page.context['exclude_url'], {**form, '_apply': '1'})
        self.assertEqual(self.client.get(url).context['report'].counts['excluded'], 1)

    def test_rule_preview(self):
        named = self.device(rack=self.ab8)
        Device.objects.create(name='old-switch', site=self.elmton, role=self.access, device_type=self.x100,
                              rack=self.ab9)
        self.assertContains(self.client.get(reverse(URL + 'namingrule_add')), 'id="naming-preview"')
        url = reverse(URL + 'namingrule_preview')
        form = {
            'name': 'Elmton switches', 'priority': 100, 'roles': [self.switch.pk], 'sites': [self.elmton.pk],
            'number_source': 'sequence', 'number_digits': 3, 'number_first': 1, 'number_scope': 'shared',
            'enforcement': 'warn', 'tag_match': 'all', 'required_values': ['site', 'role', 'device_type'],
        }
        # Editing a rule: its devices with the names the new template gives them.
        page = self.client.post(f'{url}?rule={self.switches.pk}', {**form, 'template': 'SW-{rack.name}-{n}'})
        self.assertEqual([row['name'] for row in page.context['rows']], ['SW-AB8-001', 'SW-AB9-001'])
        self.assertEqual(page.context['rows'][0]['object'], named)
        self.assertEqual(self.switches.template, NamingRule.objects.get(pk=self.switches.pk).template)
        # A new rule, tried on a device of another rule.
        page = self.client.post(url, {
            **form, 'name': 'New', 'priority': 200, 'template': 'X{n}', 'preview_object': named.pk,
        })
        self.assertEqual(page.context['tried']['name'], 'X001')
        self.assertContains(page, 'is used for this device because')
        # A broken template only shows the error.
        page = self.client.post(url, {**form, 'template': 'SW{nope}'})
        self.assertTrue(page.context['errors'])

    def limited_user(self, *grants):
        """Signs in a user with only these permissions: (model, actions[, constraints])."""
        user = get_user_model().objects.create(username='limited')
        for model, actions, *constraints in grants:
            permission = ObjectPermission.objects.create(
                name=f'{model.__name__} {actions}', actions=actions,
                constraints=constraints[0] if constraints else None,
            )
            permission.object_types.add(ObjectType.objects.get_for_model(model))
            permission.users.add(user)
        self.client.force_login(user)
        return user

    @override_settings(EXEMPT_VIEW_PERMISSIONS=[])
    def test_report_hides_rules_and_renaming_without_permission(self):
        self.device(name='old-1', rack=self.ab8)
        self.limited_user((Device, ['view', 'change']))
        page = self.client.get(reverse(URL + 'report'))
        self.assertContains(page, 'old-1')
        self.assertNotContains(page, 'Elmton switches')
        # Renames go through NetBox's import, which needs permission to add too.
        self.assertNotContains(page, 'Rename Selected')
        self.assertEqual(self.client.post(reverse(URL + 'report_rename')).status_code, 403)

    @override_settings(EXEMPT_VIEW_PERMISSIONS=[])
    def test_reserving_follows_the_permission_constraints(self):
        self.limited_user((NamingRule, ['view']), (Device, ['add']), (ReservedName, ['view', 'add'], {'name': 'other'}))
        self.switches.template = 'SW{n}'
        self.switches.save()
        response = self.client.post(reverse(URL + 'namingrule_reserve', args=[self.switches.pk]), {'count': 1})
        self.assertContains(response, 'do not have permission to reserve these names')
        api = reverse('plugins-api:netbox_naming_convention-api:reserve')
        response = self.client.post(api, {'rule': self.switches.pk}, content_type='application/json')
        self.assertEqual(response.status_code, 403)
        self.assertFalse(ReservedName.objects.exists())

    def test_report_reads_each_tree_once(self):
        url = reverse(URL + 'report')
        self.device(rack=self.ab8)
        self.client.get(url)
        with CaptureQueriesContext(connection) as few:
            self.client.get(url)
        for _i in range(5):
            self.device(rack=self.ab8)
        with CaptureQueriesContext(connection) as many:
            self.client.get(url)
        self.assertEqual(len(few), len(many))

    def test_rule_is_found_by_the_global_search(self):
        search_backend.cache([self.switches])  # NetBox does this after the save's transaction
        page = self.client.get(reverse('search'), {'q': 'Elmton switches'})
        self.assertContains(page, self.switches.get_absolute_url())
