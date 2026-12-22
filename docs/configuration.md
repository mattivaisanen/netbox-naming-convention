# Configuration

Settings go in NetBox's `configuration.py`:

```python
PLUGINS_CONFIG = {
    'netbox_naming_convention': {
        'device_form': True,
        'exclude_tag': 'naming-excluded',
    },
}
```

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `device_form` | bool | `True` | On the device, virtual machine and rack add forms, lock and gray out the name and fill it in from the matching rule, with a button to type a name instead; on the edit form, gray out a name that follows its rule and offer *Suggest again*. `False` leaves the forms as NetBox has them. Device names are still filled in on save either way; virtual machines and racks need a name on their forms then. |
| `exclude_tag` | str | `'naming-excluded'` | Slug of the tag that leaves a device, virtual machine or rack out of naming (see [Excluding objects](rules.md#excluding-objects)). The tag itself is created in NetBox as usual. Empty or `None` turns exclusion off. |

A wrong type gives a warning when you run a `manage.py` command such as
`migrate`.

Everything else is set per rule, see [Rules](rules.md).

## Permissions

| Permission | Allows |
| --- | --- |
| `netbox_naming_convention.view_namingrule` | Seeing rules, their series and the objects that don't follow them. Without it, rules are not named on the report, the form or in the API |
| `netbox_naming_convention.add_namingrule`, `change_namingrule`, `delete_namingrule` | Managing rules |
| `dcim.add_device` or `dcim.change_device` (and the same for virtual machines and racks) | Using the suggest endpoint for that kind of object (the forms use it) |
| `netbox_naming_convention.add_reservedname` | Reserving names (also needs permission to add or change that kind of object). Limits (constraints) apply to the new names |
| `netbox_naming_convention.view_reservedname`, `delete_reservedname` | Seeing reserved names, freeing them |
| (signed in) | The template reference page (*All values and filters* on the rule form) |

Naming an object needs no permission of its own: it happens as part of
saving it, with the permissions of whoever saves it. The suggest
endpoint only reads objects the user may view.

Renaming from a rule page or the report goes through NetBox's import, which
needs permission to add and change that kind of object.

An error about a refused name and the change log of a named object do mention
the rule's name, to everyone who may see them.
