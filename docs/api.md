# REST API

- `/api/plugins/naming-convention/rules/`: the rules (create, read, update,
  delete), like any NetBox object.
- `POST /api/plugins/naming-convention/suggest/`: send `object_type`
  (`device`, the default, `virtualmachine` or `rack`) and the object's values
  (`site`, `role`, `rack`, `cluster`, `device_type`, `tags` as ids, ...; or
  `id` for an existing one) and get the rule, the name, the number and the
  values it still waits for. Saves and reserves nothing. Needs permission to
  add or change that kind of object. The rule's name is null when you may
  not view the rule.
- `POST /api/plugins/naming-convention/reserve/`: reserve the next names
  (see [Reserving names](rules.md#reserving-names)). Send the values like for `suggest`, plus `count`
  (default 1, at most 100), `expires` (a date), `description` and
  optionally `rule` (an id; by default the rule that matches the values).
  Returns the reserved names. An API token must be allowed to write. Limits
  (constraints) on your permission to add reserved names apply.
- `/api/plugins/naming-convention/reservations/`: the reserved names (list,
  read, delete). Deleting one frees its name.
- `POST /api/dcim/devices/`, `/api/virtualization/virtual-machines/` and
  `/api/dcim/racks/` without a `name` get the rule's name, as in the web UI.
  For virtual machines and racks without a rule NetBox still requires a name.
- CSV import fills in names of devices only; NetBox's import form requires a
  name for virtual machines and racks.
