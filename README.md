# netbox-naming-convention

This NetBox plugin gives devices, virtual machines and racks their names. You
describe your naming convention once, as rules, and NetBox then fills in the
right name and the next free number when someone adds an object. It is for
teams whose names follow a pattern and who want to stop working out names and
numbers by hand.

For example, the rule `{site.slug|upper}-SW{n}-{rack.name}` names a new switch
in rack `R01` at the site `ams1` `AMS1-SW014-R01`, where 014 is the next free
number.

![Naming report with names that do not follow their rule and the suggested names](docs/images/naming-report.png)

## What it does

- **Fills in names** in the web UI, through the REST API and in CSV imports.
- **Shows the name on the form** before you save, and lets you type your own.
- **Keeps running numbers** per series, or reads the number from the primary IP.
- **Never renames on its own**: when a device moves, it suggests a new name.
- **Checks names**: names that don't fit a rule are listed in a report, or
  refused if the rule says so.
- **Reports** which names don't follow their rule, and renames the ones you pick.
- **Reserves names** ahead of time, for labels or an order.
- **Leaves out** objects you tag as excluded.
- **Previews** the names while you write a rule.

## Requirements

- NetBox 4.7 or later (tested on 4.7.0 and 4.7.7). On an older NetBox the
  plugin is skipped with a warning and NetBox starts without it.
- Works with
  [netbox-change-approval](https://github.com/mattivaisanen/netbox-change-approval)
  if you use it (tested with 0.5.5). It is not required.

## Installation

In NetBox's own Python environment:

```bash
pip install git+https://github.com/mattivaisanen/netbox-naming-convention.git@v0.6.0
```

Add the plugin to `configuration.py`:

```python
PLUGINS = [
    'netbox_naming_convention',
]
```

Then create its tables and restart NetBox:

```bash
python manage.py migrate netbox_naming_convention
```

Add your first rule under **Naming → Naming Rules**.

## Upgrading

Install the new version with the command above and `--upgrade`, then:

```bash
python manage.py migrate netbox_naming_convention
python manage.py reindex netbox_naming_convention
```

and restart NetBox. The second command adds existing rules to NetBox's search.
Check the [changelog](CHANGELOG.md) for changes that need your attention.

## Uninstalling

The names stay on your objects.

```bash
python manage.py prepare_naming_uninstall
python manage.py migrate netbox_naming_convention zero
```

The first command deletes NetBox's own rows about naming rules, such as change
log and journal entries, which would otherwise break pages. `--dry-run` only
lists them. Then take the plugin out of `PLUGINS`, restart NetBox and run
`pip uninstall netbox-naming-convention`.

## Documentation

- [Rules](docs/rules.md): conditions, numbers, enforcement, exclusions,
  reserved names and the report
- [Templates](docs/templates.md): values and filters for building names
- [Configuration](docs/configuration.md): settings and permissions
- [REST API](docs/api.md)
- [With netbox-change-approval](docs/change-approval.md)
- [Developer guide](DEVELOPER.md)
- [Changelog](CHANGELOG.md)

## License

Apache License 2.0. See [LICENSE](LICENSE).
