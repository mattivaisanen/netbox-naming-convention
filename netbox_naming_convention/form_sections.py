"""
Folded form sections: settings most people leave alone sit behind a heading
that opens on click. A section is open from the start when something in it
differs from the default or has an error, so no setting is ever hidden.
"""
from utilities.forms.rendering import FieldSet

#: Values that mean "nothing filled in"; '{}' is how a JSON field shows an empty object.
EMPTY = (None, '', [], (), {}, '{}', '[]', 'null')


class FoldedFieldSet(FieldSet):
    """A FieldSet drawn closed by inc/folded_form.html."""
    folded = True

    @property
    def body(self):
        """The same fields without the heading, which the fold already shows."""
        return FieldSet(*self.items)


class FoldedFormMixin:
    """For NetBoxModelForms whose fieldsets include FoldedFieldSets."""
    #: {field name: value} for fields whose starting value is not the model's default.
    fold_defaults = {}

    @property
    def sections(self):
        """[(fieldset, folded, open)] for the template."""
        return [
            (fieldset, folded, folded and any(self._needs_attention(name) for name in fieldset.items))
            for fieldset in self.fieldsets
            for folded in [getattr(fieldset, 'folded', False)]
        ]

    def _needs_attention(self, name):
        """True if the field has an error or a value other than its default."""
        if name not in self.fields:
            return False
        bound = self[name]
        if bound.errors:
            return True
        value, default = bound.value(), self._default(name)
        if hasattr(value, 'all'):
            value = list(value.all())
        if value in EMPTY or default in EMPTY:
            return (value in EMPTY) != (default in EMPTY)
        return value != default and bound.field.has_changed(default, value)

    def _default(self, name):
        if name in self.fold_defaults:
            return self.fold_defaults[name]
        field = self.fields[name]
        if field.initial not in EMPTY:
            return field.initial() if callable(field.initial) else field.initial
        if name in {f.name for f in self._meta.model._meta.concrete_fields}:
            return self._meta.model._meta.get_field(name).get_default()
        return None
