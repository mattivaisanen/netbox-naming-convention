import copy
import csv
import io
from collections import OrderedDict
from urllib.parse import urlencode

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views import View

from extras.models import Tag
from netbox.object_actions import AddObject, BulkDelete, BulkExport
from netbox.views import generic
from utilities.exceptions import PermissionsViolation
from utilities.views import ConditionalLoginRequiredMixin, get_viewname, register_model_view

from . import filtersets, forms, preview, reference, tables
from .kinds import KINDS
from .matching import (
    exclude_tag,
    find_rule,
    is_excluded,
    kind_rules,
    object_tag_slugs,
    rule_objects,
    visible_rules,
    with_shared_trees,
)
from .models import NamingRule, NamingSeries
from .naming import follows, free_reservations, number_in_name, render_name, reserve, suggest
from .report import GROUPS, REPORT_LIMIT, REPORT_SHOWN, build_report, related_fields
from .values import object_from_values

#: Most objects a rule page looks at.
RULE_PAGE_LIMIT = 2000
#: Most objects the rule page lists (with a suggested name) as not following the rule.
DRIFTED_SHOWN = 100


@register_model_view(NamingRule, 'list', path='', detail=False)
class NamingRuleListView(generic.ObjectListView):
    queryset = NamingRule.objects.prefetch_related('roles', 'device_types', 'sites', 'match_tags', 'tags')
    table = tables.NamingRuleTable
    filterset = filtersets.NamingRuleFilterSet
    filterset_form = forms.NamingRuleFilterForm
    # Only actions with a page of their own: rules have no import or bulk edit.
    actions = (AddObject, BulkExport, BulkDelete)


def may_rename(user, kind):
    """
    Whether `user` can rename from the rule page and the report. Renames go
    through NetBox's import page, which needs permission to add as well.
    """
    return user.has_perm(kind.permission('change')) and user.has_perm(kind.permission('add'))


def rule_overview(rule, user):
    """
    The series a rule's objects are in, and the objects that don't follow
    it. Only objects `user` may view are listed and counted.
    """
    visible = rule.kind.model.objects.restrict(user, 'view')
    objects = rule_objects(rule, limit=RULE_PAGE_LIMIT, objects=visible)
    series = OrderedDict()
    drifted = []
    for obj in objects:
        out, has_number = render_name(obj, rule)
        if has_number and out.series and not out.error:
            entry = series.setdefault(out.series, {
                'key': out.series, 'prefix': out.prefix, 'suffix': out.suffix, 'count': 0, 'highest': None,
                'example': obj,
            })
            number = number_in_name(
                obj.name, out.prefix, out.suffix, rule.number_scope, rule.member_suffix, rule.letters, rule.name_match,
            )
            if number is not None:
                entry['count'] += 1
                entry['highest'] = max(entry['highest'] or 0, number)
        _rule, fits = follows(obj, rule)
        if not fits:
            drifted.append(obj)
    # A suggestion costs a few queries: only for the objects the page lists.
    # Numbers suggested earlier on the page count as taken, as when renaming.
    taken = {}
    for obj in drifted[:DRIFTED_SHOWN]:
        hint = suggest(obj, rule, taken=taken)
        obj.suggested_name = hint.name if hint.ready else None
        if hint.ready and hint.number is not None:
            taken.setdefault(hint.series, set()).add(hint.number)
    stored = dict(NamingSeries.objects.filter(key__in=list(series)).values_list('key', 'high_water'))
    for entry in series.values():
        entry['high_water'] = stored.get(entry['key'], 0)
        if entry['highest'] is not None:
            entry['highest_text'] = rule.format_number(entry['highest'])
        hint = suggest(_new_like(entry['example']), rule, keep_current=False)
        entry['next'] = hint.name if hint.ready else hint.error
    return {
        'object_count': len(objects),
        'truncated': len(objects) >= RULE_PAGE_LIMIT,
        'series': list(series.values()),
        'drifted': drifted,
    }


def _new_like(obj):
    """
    A new, unsaved object with `obj`'s values: what the next object of its
    series is named. `obj` itself must not be left out of the numbers in use.
    """
    new = copy.copy(obj)
    new._state = copy.copy(obj._state)
    new._state.fields_cache = dict(obj._state.fields_cache)
    new._state.adding = True
    new.pk = None
    new.name = None
    return new


@register_model_view(NamingRule)
class NamingRuleView(generic.ObjectView):
    queryset = NamingRule.objects.prefetch_related(*NamingRule.CONDITION_FIELDS)

    def get_extra_context(self, request, instance):
        kind = instance.kind
        overview = rule_overview(instance, request.user)
        table = tables.RuleObjectTable(overview['drifted'][:DRIFTED_SHOWN], kind, orderable=False)
        conditions = [
            (instance._meta.get_field(name).verbose_name, getattr(instance, name).all())
            for name in kind.condition_fields if name != 'match_tags'
        ]
        user = request.user
        return {
            **overview, 'kind': kind, 'conditions': conditions, 'drifted_table': table,
            'drifted_count': len(overview['drifted']), 'can_rename': may_rename(user, kind),
            'reserved': instance.reserved_names.restrict(user, 'view'),
            'can_reserve': user.has_perm('netbox_naming_convention.add_reservedname'),
            'can_unreserve': user.has_perm('netbox_naming_convention.delete_reservedname'),
        }


@register_model_view(NamingRule, 'add', detail=False)
@register_model_view(NamingRule, 'edit')
class NamingRuleEditView(generic.ObjectEditView):
    queryset = NamingRule.objects.all()
    form = forms.NamingRuleForm
    template_name = 'netbox_naming_convention/folded_edit.html'
    htmx_template_name = 'netbox_naming_convention/inc/folded_form.html'


@register_model_view(NamingRule, 'delete')
class NamingRuleDeleteView(generic.ObjectDeleteView):
    queryset = NamingRule.objects.all()


@register_model_view(NamingRule, 'bulk_delete', path='delete', detail=False)
class NamingRuleBulkDeleteView(generic.BulkDeleteView):
    queryset = NamingRule.objects.all()
    filterset = filtersets.NamingRuleFilterSet
    table = tables.NamingRuleTable


@register_model_view(NamingRule, 'preview', path='preview', detail=False)
class NamingRulePreviewView(ConditionalLoginRequiredMixin, View):
    """
    The rule form posts itself here whenever it changes; the answer is the
    preview below *Try on* (see preview.py). Saves nothing.
    """
    def post(self, request):
        user = request.user
        rule = None
        if request.GET.get('rule', '').isdecimal():
            rule = get_object_or_404(NamingRule.objects.restrict(user, 'change'), pk=request.GET['rule'])
        elif not user.has_perm('netbox_naming_convention.add_namingrule'):
            raise PermissionDenied
        form = forms.NamingRuleForm(data=request.POST, instance=rule)
        form.is_valid()
        obj = form.cleaned_data.get('preview_object')
        if obj is not None and not type(obj).objects.restrict(user, 'view').filter(pk=obj.pk).exists():
            obj = None
        context = preview.preview(form, user, obj)
        return render(request, 'netbox_naming_convention/inc/rule_preview.html', context)


def _kind_from(request):
    return KINDS.get(request.GET.get('object_type')) or KINDS['device']


class TemplateReferenceView(ConditionalLoginRequiredMixin, View):
    """Everything a template can use, per object type (?object_type=). Linked from the rule form."""
    def get(self, request):
        kind = _kind_from(request)
        return render(request, 'netbox_naming_convention/reference.html', {
            'kind': kind, 'kinds': KINDS.values(), 'values': reference.VALUES[kind.key],
            'filters': reference.FILTERS, 'other': reference.OTHER,
        })


#: Most objects renamed in one go.
RENAME_LIMIT = 500


def rename_plan(kind, objects, rule=None):
    """
    (rows, skipped): the new name of each object that doesn't follow its
    rule, numbers kept distinct within the batch, and the objects that can't
    be renamed with why. With `rule`, only objects that rule names are
    renamed; without, each object goes by its own rule.
    """
    rows, skipped, taken = [], [], {}
    rules = kind_rules(kind)  # once, not per object
    for obj in objects:
        slugs = object_tag_slugs(obj)
        if is_excluded(obj, slugs):
            skipped.append((obj, _('This {kind} is excluded from naming.').format(kind=kind.label.lower())))
            continue
        own = find_rule(obj, rules, tag_slugs=slugs)
        if own is None:
            skipped.append((obj, _('No rule applies to this {kind}.').format(kind=kind.label.lower())))
            continue
        if rule is not None and own != rule:
            skipped.append((obj, _('Another rule applies to this {kind}.').format(kind=kind.label.lower())))
            continue
        hint = suggest(obj, own, taken=taken)
        if not hint.ready:
            reason = hint.error or _('Missing values: {missing}').format(missing=', '.join(hint.missing))
            skipped.append((obj, reason))
            continue
        if hint.name == obj.name:
            continue
        if hint.number is not None:
            taken.setdefault(hint.series, set()).add(hint.number)
        rows.append((obj, hint.name))
    return rows, skipped


def render_rename(request, kind, back_url, rule=None):
    """
    The rename page for the objects ticked (pk) on a rule page or the report:
    old and new names, and a button that sends them to NetBox's own import
    for that kind of object (id,name), so permissions, the change log and
    netbox-change-approval work as for any bulk edit.
    """
    if not may_rename(request.user, kind):
        raise PermissionDenied
    pks = [value for value in request.POST.getlist('pk') if value.isdecimal()][:RENAME_LIMIT]
    objects = kind.model.objects.restrict(request.user, 'change').filter(pk__in=pks).select_related(
        *related_fields(kind),
    ).prefetch_related('tags').order_by('name', 'pk')
    rows, skipped = rename_plan(kind, list(with_shared_trees(objects, kind)), rule)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator='\n')
    writer.writerow(('id', 'name'))
    writer.writerows((obj.pk, name) for obj, name in rows)
    return render(request, 'netbox_naming_convention/rename.html', {
        'rule': rule, 'kind': kind, 'rows': rows, 'skipped': skipped, 'data': out.getvalue(),
        'import_url': reverse(kind.import_view), 'back_url': back_url,
    })


@register_model_view(NamingRule, 'rename', path='rename')
class NamingRuleRenameView(ConditionalLoginRequiredMixin, View):
    """Rename objects of a rule that don't follow it (from the rule page)."""
    def post(self, request, pk):
        rule = get_object_or_404(NamingRule.objects.restrict(request.user, 'view'), pk=pk)
        return render_rename(request, rule.kind, rule.get_absolute_url(), rule)


class NamingReportView(ConditionalLoginRequiredMixin, View):
    """
    The naming report (report.py) for one kind (?object_type=), listing one
    group (?show=). Only objects the user may view are counted.
    """
    def get(self, request):
        kind = _kind_from(request)
        show = request.GET.get('show') if request.GET.get('show') in GROUPS else 'drifted'
        objects = kind.model.objects.restrict(request.user, 'view')
        result = build_report(kind, objects, show, visible_rules(request.user))
        table = tables.ReportObjectTable(result.shown, kind, orderable=False)
        to_fix = show in ('drifted', 'unnamed')
        can_change = to_fix and request.user.has_perm(kind.permission('change'))
        return render(request, 'netbox_naming_convention/report.html', {
            'report': result, 'kind': kind, 'kinds': KINDS.values(), 'show': show, 'table': table,
            'limit': REPORT_LIMIT, 'shown_limit': REPORT_SHOWN,
            'can_rename': to_fix and may_rename(request.user, kind),
            **exclude_context(request, kind, can_change),
        })


def exclude_context(request, kind, can_change):
    """
    What the report needs to offer *Exclude Selected from Naming*: the exclusion tag and
    NetBox's own bulk edit page for the kind. That page shows the objects
    with the tag filled in under *Add tags* and applies it only when the
    user confirms, so NetBox's permissions, the change log and
    netbox-change-approval work as for any bulk edit.
    """
    slug = exclude_tag()
    if not slug:
        return {'exclude_tag': ''}
    tag = Tag.objects.filter(slug=slug).first()
    context = {'exclude_tag': slug, 'exclude_tag_obj': tag}
    if tag is None:
        if request.user.has_perm('extras.add_tag'):
            context['exclude_tag_add_url'] = f"{reverse('extras:tag_add')}?{urlencode({'slug': slug, 'name': slug})}"
        return context
    if can_change:
        context['exclude_url'] = reverse(get_viewname(kind.model, 'bulk_edit'))
        context['report_url'] = request.get_full_path()
    return context


class NamingReportRenameView(ConditionalLoginRequiredMixin, View):
    """Rename objects ticked on the report, each by its own rule."""
    def post(self, request):
        kind = _kind_from(request)
        back = f"{reverse('plugins:netbox_naming_convention:report')}?object_type={kind.key}"
        return render_rename(request, kind, back)


@register_model_view(NamingRule, 'reserve', path='reserve')
class NamingRuleReserveView(ConditionalLoginRequiredMixin, View):
    """Reserve the next names of a rule (from the rule page)."""
    template_name = 'netbox_naming_convention/reserve.html'

    def _rule(self, request, pk):
        if not request.user.has_perm('netbox_naming_convention.add_reservedname'):
            raise PermissionDenied
        return get_object_or_404(NamingRule.objects.restrict(request.user, 'view'), pk=pk)

    def get(self, request, pk):
        rule = self._rule(request, pk)
        return render(request, self.template_name, {'rule': rule, 'form': forms.ReserveForm(rule)})

    def post(self, request, pk):
        rule = self._rule(request, pk)
        form = forms.ReserveForm(rule, data=request.POST)
        if form.is_valid():
            data = form.cleaned_data
            values = {key: data[key].pk if data.get(key) else None for key in form.value_fields}
            obj = object_from_values(request.user, rule.kind, values)
            try:
                reservations, error = reserve(
                    obj, rule, data['count'], expires=data['expires'], description=data['description'],
                    user=request.user,
                )
            except PermissionsViolation:
                error = _('You do not have permission to reserve these names.')
            if error is None:
                messages.success(request, _('Reserved names: {names}.').format(names=', '.join(map(str, reservations))))
                return redirect(rule.get_absolute_url())
            form.add_error(None, error)
        return render(request, self.template_name, {'rule': rule, 'form': form})


@register_model_view(NamingRule, 'unreserve', path='unreserve')
class NamingRuleUnreserveView(ConditionalLoginRequiredMixin, View):
    """Free the reserved names ticked on the rule page."""
    def post(self, request, pk):
        rule = get_object_or_404(NamingRule.objects.restrict(request.user, 'view'), pk=pk)
        pks = [value for value in request.POST.getlist('pk') if value.isdecimal()]
        deleted = free_reservations(rule.reserved_names.restrict(request.user, 'delete').filter(pk__in=pks))
        messages.success(request, _('Released reserved names: {n}.').format(n=deleted))
        return redirect(rule.get_absolute_url())
