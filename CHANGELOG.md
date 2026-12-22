# Changelog

## 0.6.0 (2026-12-22)

After upgrading, check that your enabled rules still have the conditions you
expect (see the second item under *Fixed*), and run
`python manage.py reindex netbox_naming_convention` to find existing rules in
the global search.

New:

- Naming rules are in NetBox's global search.
- `suggest/` and `reserve/` are in the API schema.
- A wrong type in the plugin's settings gives a warning in `manage.py`
  commands.

Changed:

- Reserving names through the REST API needs a token that is allowed to
  write, like every other change through the API.
- Limits (constraints) on the permission to reserve names are applied.
- Rules a user may not view are no longer named on the report, the object
  forms, the rule preview, change requests or in `suggest/`.
- *Rename Selected to Suggested Names* is shown only to users who may both
  add and change that kind of object, which NetBox's import needs.
- The report and rule pages are several times faster with many objects.
- The *Warn* setting is described as what it does: names that do not fit are
  listed on the rule page and in the naming report.
- Enforcement, name match and number scope have short labels, with the
  explanation below the field. Stored values are the same; only the `label` in
  the REST API's answers is shorter.
- Counts on the rule page are badges, and buttons use the same capitals as
  NetBox.
- Python 3.12 or later, as NetBox 4.7 needs.
- The rule form shows the needed settings and the preview first. More
  conditions and options are behind headings that open on click; a heading
  opens by itself when something in it is set.
- An empty list of naming rules says what a rule is for.
- All texts are reviewed and use clear, standard English. The enforcement
  *Refuse* is now *Require*, *Wait for* is *Required values*, *Never handed
  out* is *Excluded numbers* and *Fill gaps* is *Reuse free numbers*. Stored
  values, settings and API fields keep their names; column headings in exports
  and label texts in the API follow the new texts.

Fixed:

- Custom scripts and background imports stopped with an error when they
  saved a named device, virtual machine or rack.
- A rule is now also disabled when the last value of one of its conditions
  is deleted in the web UI or through the REST API. Before, the rule stayed
  enabled and matched more than intended. Rules already in that state are not
  changed.
- Saving only some fields of an unnamed device in a script no longer uses up a
  number.
- The rule list no longer shows *Import* and *Edit Selected* buttons, which
  led to a page that does not exist.
- Reserving a name whose text is too long gives an error message instead of a
  server error.

Removed:

- The *Naming* card on device, virtual machine and rack pages. The rule
  page and the *Naming report* still show which names follow their rules.

## 0.5.2 (2026-11-21)

New:

- `prepare_naming_uninstall` management command and an *Uninstalling*
  section in the README.

Fixed:

- Deleting the last value of a rule's condition (its only site, region,
  location, tag, ...) made the rule match everything of its kind. The rule
  is now disabled, with a change log message saying why.
- *Refuse* only applied to saves that went through validation. Names saved
  without it (NetBox's bulk rename, scripts, plugins that write in bulk) are
  now checked too.
- The reservation expiry date on the rule page follows the user's date
  format.

Changed:

- The plugin's own views follow NetBox's `LOGIN_REQUIRED` setting.
- CI tests against netbox-change-approval 0.5.4.

## 0.5.1 (2026-11-02)

Changed:

- Faster bulk saves and pages: the rules are loaded once per request
  instead of a few times per object, and parsed templates are kept.
- The netbox-change-approval note on a change request only reads objects
  the viewer may view.
- Code tidy-up: `object_from_values()` moved to `values.py`, unused code
  removed, "waiting" errors are translatable.

Fixed:

- A reserved name of a rule without `{n}` was filled in for the next new
  object. It is now kept for whoever types it in.
- The rule page showed a listed object's own number as the next name when
  gap filling was on (or the series had no history yet).
- The rule page could suggest the same new name for several objects that
  don't follow the rule; numbers are now kept apart, as on the rename page.
- A number of an expired reservation, once taken by an object, came back
  again after that object was deleted, even with gap filling off.
- In scripts and background jobs, a typed name that matched a name the
  plugin had suggested earlier (but never saved) was given a new number.

## 0.5.0 (2026-11-02)

New:

- Exclusions: devices, virtual machines and racks tagged
  `naming-excluded` (setting `exclude_tag`) are left out of every rule.
  Any name is accepted, nothing is filled in or flagged, and the naming
  report lists them in their own group, with *Exclude selected from
  naming* (through NetBox's bulk edit, so permissions and approvals apply).
  No migration.

Fixed:

- *Starts with* and *Contains*: a name with extra text may share the number
  of another object, so `APP01-new` is accepted next to `APP01` and keeps
  its name when suggested again. A plain name still needs a free number.

## 0.4.0 (2026-11-01)

New:

- *Name match* per rule: *Exact*, *Starts with*, *Contains* or *Ends with*.
  With *Starts with*, names such as `APP01-old` and `APP01-test` follow the
  rule `APP{n}`, both as number 1. Numbers in names with extra text count
  as used, and an edited object keeps its extra text when suggested again.
  Needs migration 0009.

## 0.3.0 (2026-11-01)

New:

- *Member suffix* per rule, for stack or cluster members: with `-#`, names
  such as `SW005-1` and `SW005-2` follow the rule `SW{n}`, share number 5
  (which then is not a gap) and keep their ending when suggested again.
- Letter counter: `{a-z}` or `{A-Z}` in a template counts a to z instead
  of digits, such as `{rack.name}{a-z}` for `R07a`, `R07b`.
- Reserve names ahead of time: *Reserve names* on a rule page (or
  `POST /api/plugins/naming-convention/reserve/`) takes the next names of
  the rule for devices, virtual machines or racks that aren't in NetBox
  yet, for labels or an order. Nobody else gets those numbers; saving an
  object with the reserved name uses it up. Reservations can expire, and
  the rule page frees them.

Fixed:

- A reservation that expired or was freed lost its number for good when
  gap filling was off. Its number now goes back to the series and is
  handed out again first.
- Names padded differently from the rule (`SW0005` or `SW05` for a 3-digit
  rule) counted as following it. They are now reported as not following,
  and refused under *Refuse*.
- With netbox-change-approval: a device whose create request is rejected,
  withdrawn, sent back or expires gives its number back to the series. The
  next device gets it, even with gap filling off and even when later
  numbers were handed out meanwhile. A device deleted after approval still
  keeps its number, as before. Nothing changes without change-approval.
- Changing what a rule names (say from devices to racks) on the rule form
  kept the old kind's conditions, such as device roles, out of sight. The
  API then refused every edit of the rule. They are now cleared.

## 0.2.0 (2026-10-26)

New:

- Naming report (*Naming → Naming Report*): every device, virtual machine
  or rack whose name doesn't follow its rule, that has no name yet, or that
  no rule names, with the suggested names and *Rename selected*.
- Rules can name virtual machines and racks too. A rule's *Names* field
  says which; the form then shows that kind's conditions (clusters,
  virtual machine types, rack roles, rack types...), *Wait for* values and
  template values (`{cluster.name}`, `{rack.facility_id}`...). Virtual
  machine and rack forms get the same locked name field, the naming panel
  and *Suggest again*, the REST API fills in their names, and the rule page
  renames them in bulk. Devices, virtual machines and racks count their
  numbers separately. Existing rules keep naming devices. A virtual
  machine with only a cluster is matched and named with the cluster's site,
  the site NetBox gives it when it is saved.
- The rule form previews the rule as you type: what names look like, the
  names it would give the first ten of its devices, and the name a device
  you pick would get (and whether another rule names it first). Nothing is
  saved.
- *Wait for* per rule: the fields that must be set before the name is
  filled in. New rules wait for site, device role and device type.
- The hint under the device name is on separate lines: the rule, what
  names look like with the missing parts marked (`[Rack]`), and what it
  still waits for, by the form's own field names.
- Filters for the whole name per rule, such as `ascii|nospace|lower`, so
  you don't have to repeat them on every value of the template.
- The rule form links to a reference page in NetBox with every value and
  filter a template can use.
- The rule form shows only the number fields that apply: first and last
  number, numbers never handed out and gap filling for running numbers, the
  IP pattern for numbers from the IP.
- The device add form keeps the name locked from the start, until the role
  and device type show whether a rule names the device. The edit form grays
  out a name that follows its rule too; the pencil button unlocks it.
- The device's change log entry says when its name came from a rule, the
  device page shows whether the rule filled the name in or suggested it, and
  with netbox-change-approval the change request page says whether the
  name was filled in by the rule, follows it, or doesn't.
- Devices that don't follow their rule can be renamed in bulk from the
  rule page: tick them, check old and new names, confirm. The renames go
  through NetBox's device import (change log, approvals).
- The name hint on the device form says what the convention is, such as
  "Naming convention for "Switches" is AMS1-SW###-R02, suggested name:
  AMS1-SW014-R02", instead of only the rule's name.

Changed:

- Menu items, page titles and card titles use Title Case, as NetBox does
  (*Naming Rules*, *Naming Report*).
- The locked name field takes its gray from the NetBox theme only, so it
  follows dark mode and custom themes.
- Tested with netbox-change-approval 0.4.0.

Fixed:

- Security: an advanced condition could look into data sources (their
  credentials), webhooks and their secrets, object permissions and the
  change log, so someone who may edit rules could read them one character
  at a time through the rule preview. Such conditions are now refused.
- A rule page listed and counted devices, virtual machines and racks the
  user may not view. It now shows only those they may.
- A rule that reads its number from the primary IP and refuses names that
  don't fit refused a correctly typed name on a new device, because a new
  device has no primary IP yet. The name is now checked by its shape until
  the device has one.
- The rule page and the preview were slow for rules with regions,
  locations or roles that have many children.
- The virtual machine form showed no name once a virtual machine type was
  chosen: NetBox redraws the form then, and the name hint stayed on the old
  field.
- *Rename selected to the suggested names* on a rule page had no
  checkboxes to select with.
- With two rules on the same priority, the one first by name won, even
  when the other matched more (a switch tagged OT got the general switch
  rule). Now the rule with more kinds of conditions wins on a tie.
- The grayed-out name field was hard to tell from a normal one. It is now
  clearly gray.
- Examples in the documentation and help texts are generic.
- On the edit form, typing in the name field changed the suggestion to the
  next free number. The suggestion now comes from the name the device has.
- A device renamed by hand was offered a new number. It now gets back the
  number the rule gave it, while no other device has taken it.
- One device with a name above the rule's range, such as SW5000 in a
  3-digit series, made the series "full" for every new device. Numbers
  above the range are now ignored when picking the next one.
- A name typed by hand with a very long number (SW99999999999) made saving
  the device fail with a server error. Numbers outside the rule's range are
  no longer remembered as handed out.
- A large range in *Numbers never handed out*, such as `1-999999000`, made
  saving a device take minutes. Skipped ranges are now jumped over at once.
- When the number shown on the form was taken by someone else and the
  series had no other free number, the device was saved with the taken
  number anyway. Saving now stops with "The series ... is full".
- The advanced condition could follow a device's relations to users, so
  someone who may edit rules could test a user's password hash one
  character at a time. Conditions can't reach users, their API tokens or
  preferences any more, and the rule form refuses fields devices don't have.
- The rule page and *Rename selected* ran many database queries per device;
  they run far fewer now.
- On the device form, clearing a field the name waits for (such as the
  site) after a rule had filled in the name left the name field open to
  typing, or kept the old suggestion on the edit form. The name is now
  taken away and the field waits again until the field is set.

## 0.1.0 (2026-10-23)

New:

- Naming rules for devices: what kind of device (role or device type) and
  optionally site, region, location, tags, tenant, platform, status or an
  advanced condition; a template of fixed text, values cut from names and a
  number; digits, number range, numbers never handed out, gap filling and
  number scope per rule.
- Devices saved without a name get their rule's name, in the web UI, the
  REST API and CSV imports. Two devices saved at the same time never get the
  same number.
- The device add form grays out the name and fills it in from the rule,
  with a button to type your own. The edit form offers *Suggest again* and
  never renames on its own.
- Numbers can come from the device's primary IP (mask or regular
  expression).
- Enforcement per rule: off, warn, or refuse names that don't follow the
  rule.
- Rule pages with each series, its highest number and next name, and the
  devices that don't follow the rule. A naming panel on every named device.
- REST API for rules and a `suggest` endpoint.
