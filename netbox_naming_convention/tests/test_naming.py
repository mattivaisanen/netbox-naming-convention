"""Naming devices on save: numbers, series, enforcement, editing."""
import datetime
import threading
import uuid

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.test import RequestFactory, TestCase, TransactionTestCase

from dcim.choices import InterfaceTypeChoices
from dcim.models import Device, Interface, Site
from extras.models import Tag
from ipam.models import IPAddress
from netbox.context_managers import event_tracking
from utilities.exceptions import AbortRequest
from utilities.request import copy_safe_request

from ..models import (
    EnforcementChoices,
    NameMatchChoices,
    NamingRule,
    NamingSeries,
    NumberScopeChoices,
    NumberSourceChoices,
    ReservedName,
)
from ..naming import follows, reserve, suggest
from .utils import NetBoxData


class NamingTests(NetBoxData, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.make_netbox()
        cls.switches = cls.rule(roles=[cls.switch], sites=[cls.elmton], name='Elmton switches')

    def test_new_device_gets_the_rules_name(self):
        self.assertEqual(self.device(rack=self.ab8).name, 'EXELSWI001_AB8')
        self.assertEqual(self.device(rack=self.ab9).name, 'EXELSWI002_AB9')

    def test_rules_kept_per_request_until_a_rule_changes(self):
        # A CSV import saves many devices in one request: rules load once,
        # and a rule changed in the same request applies at once.
        request = RequestFactory().post('/')
        request.id = uuid.uuid4()
        request.user = get_user_model().objects.create_user(username='importer')
        with event_tracking(request):
            self.assertEqual(self.device(rack=self.ab8).name, 'EXELSWI001_AB8')
            self.switches.template = 'SW{n}'
            self.switches.save()
            self.assertEqual(self.device(rack=self.ab8).name, 'SW001')

    def test_more_specific_rule_wins_on_equal_priority(self):
        # Named so it sorts before the tagged rule: the name must not decide.
        self.rule(roles=[self.switch], name='A switches', template='SW{n}')
        self.switches.delete()
        self.rule(roles=[self.switch], match_tags=[self.lab], name='LAB switches', template='LAB-SW{n}')
        self.assertEqual(self.device(rack=self.ab8, tags=[self.lab]).name, 'LAB-SW001')
        self.assertEqual(self.device(rack=self.ab8).name, 'SW001')

    def test_priority_still_comes_first(self):
        self.switches.delete()
        self.rule(roles=[self.switch], name='General', template='SW{n}', priority=10)
        self.rule(roles=[self.switch], match_tags=[self.lab], name='LAB switches', template='LAB-SW{n}')
        self.assertEqual(self.device(rack=self.ab8, tags=[self.lab]).name, 'SW001')

    def test_rule_waits_for_its_required_values(self):
        self.assertEqual(self.switches.required_values, ['site', 'role', 'device_type'])
        self.switches.template = 'SW{n}'
        self.switches.required_values = ['site', 'role', 'device_type', 'rack']
        self.switches.save()
        waiting = suggest(self.device(save=False))
        self.assertEqual((waiting.ready, waiting.missing), (False, ['rack']))
        self.assertIsNone(self.device().name)
        self.assertEqual(self.device(rack=self.ab8).name, 'SW001')
        self.switches.required_values = []
        self.switches.save()
        self.assertEqual(self.device().name, 'SW002')

    def test_filters_for_the_whole_name(self):
        self.switches.template = '{site.name} SW-{n}{rack.name|before:-|optional}'
        self.switches.name_filters = 'ascii|nospace|lower'
        self.switches.save()
        self.assertEqual(self.device(rack=self.ab8).name, 'elmtonsw-001-ab8')
        self.assertEqual(self.device().name, 'elmtonsw-002')
        self.switches.template = '{site.name} SW-{n}-{rack.name}'
        self.switches.save()
        self.assertEqual(suggest(self.device(save=False)).pattern, 'elmtonsw-###-<rack>')

    def test_whole_name_filters_are_checked(self):
        self.switches.name_filters = 'lower|first:3'
        with self.assertRaises(ValidationError) as caught:
            self.switches.full_clean()
        self.assertIn('name_filters', caught.exception.message_dict)

    def test_suggestion_has_a_readable_pattern(self):
        self.assertEqual(suggest(self.device(rack=self.ab8, save=False)).pattern, 'EXELSWI###_AB8')
        self.assertEqual(suggest(self.device(save=False)).pattern, 'EXELSWI###_<rack>')

    def test_drifted_device_gets_its_earlier_number_back(self):
        device = self.device(rack=self.ab8)
        self.device(rack=self.ab8)  # EXELSWI002_AB8
        device.name = 'EXTTSWI001'
        device.save()
        self.assertEqual(suggest(device).name, 'EXELSWI001_AB8')
        # Once someone else has 001, the device gets the next free number.
        Device.objects.filter(name='EXELSWI002_AB8').update(name='EXELSWI001_AB9')
        self.assertEqual(suggest(device).name, 'EXELSWI003_AB8')

    def test_suggestions_for_several_devices_are_distinct(self):
        first, second = self.device(rack=self.ab8, save=False), self.device(rack=self.ab9, save=False)
        taken = {}
        one = suggest(first, taken=taken)
        taken.setdefault(one.series, set()).add(one.number)
        self.assertEqual((one.name, suggest(second, taken=taken).name), ('EXELSWI001_AB8', 'EXELSWI002_AB9'))

    def test_child_role_matches(self):
        # The rule is for Switch; Access (its child) matches. A device with
        # role Switch itself matches too, but its role has no parent, so the
        # name waits for the value {role.parent.name} needs.
        device = self.device(role=self.switch, rack=self.ab8)
        self.assertIsNone(device.name)
        self.assertEqual(suggest(device).missing, ['role.parent'])

    def test_other_site_is_not_named(self):
        self.assertIsNone(self.device(site=self.fairford).name)

    def test_existing_names_count(self):
        Device.objects.create(name='exelswi153_old', site=self.elmton, role=self.access, device_type=self.x100)
        self.assertEqual(self.device(rack=self.ab8).name, 'EXELSWI154_AB8')

    def test_longer_number_is_not_another_series(self):
        Device.objects.create(name='EXELSWI1540', site=self.fairford, role=self.router, device_type=self.x100)
        Device.objects.create(name='EXELSWIX9', site=self.fairford, role=self.router, device_type=self.x100)
        self.switches.number_last = 9999
        self.switches.save()
        self.assertEqual(self.device(rack=self.ab8).name, 'EXELSWI1541_AB8')

    def test_deleted_number_does_not_come_back(self):
        self.device(rack=self.ab8)
        second = self.device(rack=self.ab8)
        second.delete()
        self.assertEqual(self.device(rack=self.ab8).name, 'EXELSWI003_AB8')
        self.assertEqual(NamingSeries.objects.get(key='device:exelswi').high_water, 3)

    def test_fill_gaps(self):
        self.switches.fill_gaps = True
        self.switches.save()
        self.device(rack=self.ab8)
        second = self.device(rack=self.ab8)
        self.device(rack=self.ab8)
        second.delete()
        self.assertEqual(self.device(rack=self.ab9).name, 'EXELSWI002_AB9')

    def test_whole_name_scope(self):
        self.switches.number_scope = NumberScopeChoices.NAME
        self.switches.save()
        self.assertEqual(self.device(rack=self.ab8).name, 'EXELSWI001_AB8')
        self.assertEqual(self.device(rack=self.ab9).name, 'EXELSWI001_AB9')
        self.assertEqual(self.device(rack=self.ab8).name, 'EXELSWI002_AB8')

    def test_digits_range_and_skip(self):
        self.switches.number_digits = 4
        self.switches.number_first = 10
        self.switches.skip_numbers = '10-11'
        self.switches.save()
        self.assertEqual(self.device(rack=self.ab8).name, 'EXELSWI0012_AB8')

    def test_full_series_refuses(self):
        self.switches.number_last = 1
        self.switches.save()
        self.device(rack=self.ab8)
        with self.assertRaises(ValidationError) as caught:
            self.device(rack=self.ab8)
        self.assertIn('no free numbers', str(caught.exception))

    def test_fixed_text_and_optional_rack(self):
        self.switches.template = 'EXELSWI{n}{rack.name|before:_|optional}'
        self.switches.save()
        self.assertEqual(self.device().name, 'EXELSWI001')
        self.assertEqual(self.device(rack=self.ab8).name, 'EXELSWI002_AB8')

    def test_waits_for_missing_value(self):
        device = self.device()
        self.assertIsNone(device.name)
        self.assertEqual(suggest(device).missing, ['rack'])

    def test_waiting_refused_when_enforced(self):
        self.switches.enforcement = EnforcementChoices.REFUSE
        self.switches.save()
        with self.assertRaises(ValidationError):
            self.device()

    def test_typed_name_is_kept(self):
        self.assertEqual(self.device(name='my-switch', rack=self.ab8).name, 'my-switch')

    def test_typed_name_in_series_is_remembered(self):
        self.device(name='EXELSWI050_AB8', rack=self.ab8).delete()
        self.assertEqual(self.device(rack=self.ab8).name, 'EXELSWI051_AB8')

    def test_typed_name_above_the_range_is_not_remembered(self):
        # Too big for the high-water column, and not the rule's to hand out.
        self.device(name='EXELSWI99999999999_AB8', rack=self.ab8)
        self.assertFalse(NamingSeries.objects.filter(key='device:exelswi', high_water__gt=0).exists())
        self.assertEqual(self.device(rack=self.ab8).name, 'EXELSWI001_AB8')

    def test_number_taken_between_validation_and_save_is_refused(self):
        self.switches.number_last = 1
        self.switches.save()
        device = self.device(rack=self.ab8, save=False)
        device.full_clean()
        self.assertEqual(device.name, 'EXELSWI001_AB8')
        self.device(name='EXELSWI001_AB9', rack=self.ab9)  # takes the last number meanwhile
        with self.assertRaises(AbortRequest):
            device.save()

    def test_refuse_enforcement(self):
        self.switches.enforcement = EnforcementChoices.REFUSE
        self.switches.save()
        with self.assertRaises(ValidationError):
            self.device(name='my-switch', rack=self.ab8)
        with self.assertRaises(ValidationError):
            self.device(name='EXELSWI005_AB9', rack=self.ab8)  # wrong rack part
        self.assertEqual(self.device(name='EXELSWI005_AB8', rack=self.ab8).name, 'EXELSWI005_AB8')
        with self.assertRaises(ValidationError) as caught:
            self.device(name='EXELSWI005_AB9', rack=self.ab9)  # number already used
        self.assertIn('already used', str(caught.exception))
        # Padded differently from the rule's 3 digits.
        with self.assertRaises(ValidationError):
            self.device(name='EXELSWI0006_AB8', rack=self.ab8)

    def test_excluded_devices_skip_the_rules(self):
        excluded = Tag.objects.create(name='Naming excluded', slug='naming-excluded')
        self.switches.enforcement = EnforcementChoices.REFUSE
        self.switches.save()
        # Any name is accepted, a missing one is not filled in, and nothing is flagged.
        typed = self.device(name='my-switch', rack=self.ab8, tags=[excluded])
        self.assertEqual(typed.name, 'my-switch')
        self.assertEqual(follows(typed), (None, None))
        self.assertIsNone(self.device(rack=self.ab8, tags=[excluded]).name)
        self.assertEqual(self.device(rack=self.ab8).name, 'EXELSWI001_AB8')

    def test_stack_members_share_a_number(self):
        self.switches.template = 'SW{n}'
        self.switches.member_suffix = '-#'
        self.switches.enforcement = EnforcementChoices.REFUSE
        self.switches.fill_gaps = True
        self.switches.number_first = 5
        self.switches.save()
        first = self.device(name='SW005-1')
        self.device(name='SW005-2')  # another member of the same stack
        self.assertTrue(follows(first)[1])
        self.assertEqual(suggest(first).name, 'SW005-1')  # keeps its ending
        self.assertEqual(self.device().name, 'SW006')  # 5 is used, not a gap
        with self.assertRaises(ValidationError):
            self.device(name='SW007-A')
        self.switches.member_suffix = '#'
        with self.assertRaises(ValidationError):
            self.switches.full_clean()

    def test_name_match_allows_extra_text(self):
        self.switches.template = 'SW{n}'
        self.switches.name_match = NameMatchChoices.START
        self.switches.enforcement = EnforcementChoices.REFUSE
        self.switches.save()
        first = self.device(name='SW001-old')
        self.device(name='SW002-backup')
        self.assertTrue(follows(first)[1])
        self.assertEqual(suggest(first).name, 'SW001-old')  # keeps its extra text
        self.assertEqual(self.device().name, 'SW003')  # suggested names have none
        with self.assertRaises(ValidationError):
            self.device(name='x-SW004')  # text before is not allowed by "start"
        # A name with extra text shares the number (a replacement next to the
        # original) and keeps it when suggested again; a plain name does not.
        other = self.device(name='SW002-other')
        self.assertEqual(suggest(other).name, 'SW002-other')
        with self.assertRaises(ValidationError) as caught:
            self.device(name='SW002')
        self.assertIn('already used', str(caught.exception))
        self.switches.name_match = NameMatchChoices.CONTAINS
        self.switches.save()
        self.assertEqual(self.device(name='x-SW004-y').name, 'x-SW004-y')
        self.assertEqual(self.device().name, 'SW005')
        self.switches.name_match = NameMatchChoices.END
        self.switches.save()
        self.assertTrue(follows(self.device(name='x-SW006'))[1])
        self.assertFalse(follows(first)[1])

    def test_warn_allows_any_name(self):
        self.assertEqual(self.device(name='whatever', rack=self.ab8).name, 'whatever')

    def test_edit_never_renames(self):
        device = self.device(rack=self.ab8)
        device.rack = self.ab9
        device.full_clean()
        device.save()
        device.refresh_from_db()
        self.assertEqual(device.name, 'EXELSWI001_AB8')
        # The suggestion keeps the device's number in its series.
        result = suggest(device)
        self.assertEqual((result.name, result.kept_number), ('EXELSWI001_AB9', True))

    def test_legacy_name_not_refused_on_other_edits(self):
        device = Device.objects.create(name='legacy', site=self.elmton, role=self.access, device_type=self.x100,
                                       rack=self.ab8)
        self.switches.enforcement = EnforcementChoices.REFUSE
        self.switches.save()
        device.serial = 'X1'
        device.full_clean()
        device.save()
        device.name = 'still-legacy'
        with self.assertRaises(ValidationError):
            device.full_clean()

    def test_refuse_also_applies_without_validation(self):
        # NetBox's bulk rename, scripts and bulk writers call save() only.
        device = self.device(rack=self.ab8)
        self.switches.enforcement = EnforcementChoices.REFUSE
        self.switches.save()
        device.name = 'renamed-switch'
        with self.assertRaises(AbortRequest):
            device.save()
        device.name = 'EXELSWI007_AB8'
        device.save()  # fits the rule
        device.serial = 'X1'
        device.save()  # name unchanged

    def test_rule_disabled_when_last_value_of_condition_deleted(self):
        other = Site.objects.create(name='Ashdale', slug='ashdale')
        spare = Site.objects.create(name='Dunmore', slug='dunmore')
        self.switches.sites.set([other, spare])
        other.delete()
        self.switches.refresh_from_db()
        self.assertTrue(self.switches.enabled)
        spare.delete()
        self.switches.refresh_from_db()
        self.assertFalse(self.switches.enabled)
        self.assertIsNone(self.device(site=self.fairford, rack=None).name)

    def test_rule_disabled_when_all_values_deleted_at_once(self):
        tag = Tag.objects.create(name='core', slug='core')
        other = Tag.objects.create(name='edge', slug='edge')
        self.switches.match_tags.set([tag, other])
        Tag.objects.filter(pk__in=[tag.pk, other.pk]).delete()
        self.switches.refresh_from_db()
        self.assertFalse(self.switches.enabled)

    def test_script_request(self):
        # Scripts and background jobs run with NetBox's copy of the request.
        request = RequestFactory().post('/')
        request.id, request.user = uuid.uuid4(), get_user_model().objects.create(username='script')
        with event_tracking(copy_safe_request(request)):
            self.assertEqual(self.device(name='typed-name', role=self.router).name, 'typed-name')
            self.assertEqual(self.device(rack=self.ab8).name, 'EXELSWI001_AB8')

    def test_saving_other_fields_takes_no_number(self):
        device, = Device.objects.bulk_create([self.device(rack=self.ab8, save=False)])
        device.serial = 'X1'
        device.save(update_fields=['serial'])
        self.assertFalse(NamingSeries.objects.exists())
        device.save()
        self.assertEqual(device.name, 'EXELSWI001_AB8')

    def test_too_long_text_is_an_error(self):
        self.switches.template = '{site.cf.code}{n}'
        self.elmton.custom_field_data = {'code': 'x' * 300}
        reservations, error = reserve(self.device(rack=self.ab8, save=False), self.switches)
        self.assertEqual(reservations, [])
        self.assertIn('is longer than 64', error)

    def test_priority_and_tags(self):
        lab = self.rule(roles=[self.router], sites=[self.elmton], match_tags=[self.lab], priority=10,
                       template='EXELROT{n}', name='LAB routers')
        self.rule(roles=[self.router], sites=[self.elmton], priority=100, template='EXELRO{n}', name='Routers')
        self.assertEqual(self.device(role=self.router, tags=[self.lab]).name, 'EXELROT001')
        self.assertEqual(self.device(role=self.router).name, 'EXELRO001')
        lab.tag_match = 'any'
        lab.save()
        self.assertEqual(self.device(role=self.router, tags=[self.lab]).name, 'EXELROT002')

    def test_disabled_rule(self):
        self.switches.enabled = False
        self.switches.save()
        self.assertIsNone(self.device(rack=self.ab8).name)

    def test_advanced_condition(self):
        self.switches.constraint = {'serial__startswith': 'FOC'}
        self.switches.save()
        self.assertIsNone(self.device(rack=self.ab8, serial='ABC').name)
        self.assertEqual(self.device(rack=self.ab8, serial='FOC1').name, 'EXELSWI001_AB8')

    def test_advanced_condition_cannot_read_private_data(self):
        secret = {'journal_entries__created_by__password__startswith': 'pbkdf2'}
        data_source = {'config_template__data_source__parameters__contains': 'password'}
        webhook = {'role__tags__object_types__event_rules__name': 'x'}
        for constraint in (secret, data_source, webhook, {'nonsense__exact': 1}):
            self.switches.constraint = constraint
            with self.assertRaises(ValidationError) as caught:
                self.switches.full_clean()
            self.assertIn('constraint', caught.exception.message_dict)
        # A rule saved with it anyway (through the database) never matches.
        NamingRule.objects.filter(pk=self.switches.pk).update(constraint=secret)
        self.assertIsNone(self.device(rack=self.ab8).name)

    def test_rule_needs_valid_template(self):
        self.switches.template = '{site}'
        with self.assertRaises(ValidationError):
            self.switches.full_clean()

    def test_save_without_validation_is_named_too(self):
        device = Device(site=self.elmton, role=self.access, device_type=self.x100, rack=self.ab8)
        device.save()
        self.assertEqual(device.name, 'EXELSWI001_AB8')


    def test_reserved_fixed_name_is_not_filled_in(self):
        router = self.rule(roles=[self.router], name='Router', template='EX{site.name|first:2|upper}-RTR')
        reserve(self.device(role=self.router, save=False), router)
        with self.assertRaises(ValidationError):
            self.device(role=self.router)
        # Typing the reserved name uses the reservation.
        self.assertEqual(self.device(name='EXEL-RTR', role=self.router).name, 'EXEL-RTR')
        self.assertFalse(ReservedName.objects.exists())

    def test_number_of_an_expired_reservation_is_used_up_once(self):
        reserve(self.device(rack=self.ab8, save=False), self.switches, expires=datetime.date(2000, 1, 1))
        # Another rack, same series: the expired number goes out again, once.
        device = self.device(rack=self.ab9)
        self.assertEqual(device.name, 'EXELSWI001_AB9')
        self.assertFalse(ReservedName.objects.exists())
        device.delete()
        self.assertEqual(self.device(rack=self.ab9).name, 'EXELSWI002_AB9')


    def test_typed_name_is_kept_after_an_unsaved_suggestion(self):
        # A script validates a device without saving it, then types that
        # same name for another device later: the typed name stays.
        self.device(rack=self.ab8, save=False).full_clean()
        self.device(name='EXELSWI005_AB8', rack=self.ab8)
        self.assertEqual(self.device(name='EXELSWI001_AB8', rack=self.ab8).name, 'EXELSWI001_AB8')


class LetterCounterTests(NetBoxData, TestCase):
    """{rack.name}{a-z}: the rack's name and one letter, a to z."""
    @classmethod
    def setUpTestData(cls):
        cls.make_netbox()
        cls.letters = cls.rule(roles=[cls.switch], template='{rack.name}{a-z}', number_scope=NumberScopeChoices.NAME)

    def test_letters_count_per_rack(self):
        self.assertEqual(self.device(rack=self.ab8).name, 'AB8a')
        self.assertEqual(self.device(rack=self.ab8).name, 'AB8b')
        self.assertEqual(self.device(rack=self.ab9).name, 'AB9a')
        # Typed in another case or before the rule existed, a name still counts.
        self.device(name='AB8D', rack=self.ab8)
        self.assertEqual(self.device(rack=self.ab8).name, 'AB8e')

    def test_follows_and_refuses(self):
        self.letters.enforcement = EnforcementChoices.REFUSE
        self.letters.skip_numbers = 'a'
        self.letters.save()
        self.assertEqual(self.device(rack=self.ab8).name, 'AB8b')
        for name in ('AB8', 'AB8bb', 'AB81', 'AB8a'):
            with self.assertRaises(ValidationError, msg=name):
                self.device(name=name, rack=self.ab8)
        device = self.device(name='AB8z', rack=self.ab8)
        self.assertEqual(follows(device), (self.letters, True))

    def test_series_full_after_z(self):
        self.letters.number_last = 2
        self.letters.save()
        self.device(rack=self.ab8)
        self.device(rack=self.ab8)
        self.assertIn('no free numbers', suggest(self.device(rack=self.ab8, save=False)).error)

    def test_rule_checks(self):
        self.letters.number_last = 27
        with self.assertRaises(ValidationError):
            self.letters.full_clean()
        self.letters.number_last = None
        self.letters.number_source = NumberSourceChoices.IP
        self.letters.ip_pattern = '*.*.*.N'
        with self.assertRaises(ValidationError):
            self.letters.full_clean()


class NumberFromIPTests(NetBoxData, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.make_netbox()
        cls.rule(roles=[cls.switch], template='exelswi{n}', number_source=NumberSourceChoices.IP,
                 ip_pattern='*.*.*.N')

    def add_primary(self, device, address):
        interface = Interface.objects.create(device=device, name='vlan10', type=InterfaceTypeChoices.TYPE_VIRTUAL)
        ip = IPAddress.objects.create(address=address, assigned_object=interface)
        device.primary_ip4 = ip
        device.full_clean()
        device.save()
        return device

    def test_named_once_it_has_a_primary_ip(self):
        device = self.device()
        self.assertIsNone(device.name)
        self.add_primary(device, '10.20.30.6/24')
        device.refresh_from_db()
        self.assertEqual(device.name, 'exelswi006')

    def test_named_when_netbox_sets_primary_ip_without_validating(self):
        device = self.device()
        interface = Interface.objects.create(device=device, name='vlan10', type=InterfaceTypeChoices.TYPE_VIRTUAL)
        device.primary_ip4 = IPAddress.objects.create(address='10.20.30.7/24', assigned_object=interface)
        device.save()
        device.refresh_from_db()
        self.assertEqual(device.name, 'exelswi007')

    def test_typed_name_accepted_before_the_primary_ip_is_set(self):
        NamingRule.objects.update(enforcement=EnforcementChoices.REFUSE)
        self.assertEqual(self.device(name='exelswi006').name, 'exelswi006')
        with self.assertRaises(ValidationError):
            self.device(name='other006')

    def test_same_number_twice_is_refused(self):
        self.add_primary(self.device(), '10.20.30.6/24')
        other = self.device()
        with self.assertRaises(ValidationError):
            self.add_primary(other, '10.0.0.6/24')


class ConcurrencyTests(NetBoxData, TransactionTestCase):
    """Two devices saved at the same time get different numbers."""

    def setUp(self):
        self.make_netbox()
        self.rule(roles=[self.switch], template='EXELSWI{n}')

    def test_parallel_saves(self):
        names = []
        errors = []
        barrier = threading.Barrier(2)

        def create():
            try:
                barrier.wait()
                with transaction.atomic():
                    device = self.device(save=False)
                    device.full_clean()
                    device.save()
                    names.append(device.name)
            except Exception as e:  # noqa: BLE001
                errors.append(e)
            finally:
                connection.close()

        threads = [threading.Thread(target=create) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(sorted(names), ['EXELSWI001', 'EXELSWI002'])
