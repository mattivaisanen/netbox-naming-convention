# Rules

Under **Naming → Naming Rules**. Rules are checked by priority (lowest
first); the first enabled rule that matches a device names it. On the same
priority, the rule with more kinds of conditions is checked first, so a rule
for switches tagged `lab` wins over one for all switches; after that, by
name. Set different priorities when you want a fixed order.

An empty condition matches anything. So when the last value of a condition
is deleted (say the only site a rule lists), the rule is disabled rather than
starting to name objects everywhere. Its change log says why; enable it again
once its conditions are right.

| Field | Meaning |
| --- | --- |
| Applies to | What the rule names: devices, virtual machines or racks. The form shows the conditions, *Required values* values and template values of that kind. |
| Roles, device types | Devices: what kind of device the rule is for. At least one is required. Child roles match too: a rule for *Switch* covers *Switch / Access*. |
| Roles, virtual machine types, clusters | Virtual machines, optional. A rule without conditions names every virtual machine. |
| Rack roles, rack types | Racks, optional. A rule without conditions names every rack. |
| Regions, site groups, sites, locations, tenants, platforms, statuses | Optional. Within one field any listed value matches; all fields that have values must match. Child regions and locations match too. |
| Device tags, tag match | Optional. The device needs all (or any) of the tags, for categories of devices that roles don't tell apart. |
| Advanced condition | Optional. A filter in NetBox's permission-constraint format, such as `{"serial__startswith": "FOC"}`, or a list of filters of which any may match. Users, tokens and permissions, data sources, the change log, content types, webhooks and event rules can't be used. |
| Template | How the name is built, see [Templates](templates.md). |
| Required values | The fields that must be set before the name is filled in, besides the values the template uses, such as site, location, rack, role, device type, cluster, tenant, platform, serial number or asset tag (the form lists those of the rule's kind). New device rules wait for site, role and device type (what the device form requires), rack rules for the site, virtual machine rules for nothing. |
| Filters for the whole name | Optional. Filters applied to the whole name after the template, such as `ascii\|nospace\|lower`: `upper`, `lower`, `ascii`, `alnum`, `nospace`, `replace:old:new`. The number is never changed. |
| Name match | *Exact* (default): the name is exactly what the rule builds. *Starts with*: anything may follow it, so `APP01-old` and `APP01-test` both follow `APP{n}` as number 1. *Contains*: anything may come before and after it. *Ends with*: anything may come before it. Numbers are read from such names too, so their numbers count as used. A name with extra text may share a number already in use (`APP01-new` next to `APP01`); a plain name needs a free one. New names are suggested without extra text; an edited object keeps its own. The suggestion hint marks the free part with `*`, as in `APP##*`. |
| Number source | *Running number* or *From the primary IP address*. |
| Digits | Numbers are padded with zeros to this many digits (3 gives `007`). Numbers from the IP too; 1 leaves them as they are. Not used by a letter counter. |
| First number, last number | Running numbers only. The range numbers are taken from. The last number defaults to the largest the digits allow (999 for 3), or 26 (`z`) for a letter counter, where `a` is 1. |
| Numbers never handed out | Running numbers only. For example `0, 100-199`, or letters for a letter counter: `i, o, x-z`. |
| Reuse free numbers | Running numbers only. On: the lowest number no device has now, including those of deleted devices. Off: one more than the highest number ever handed out, so gaps are never refilled (a name with a free number can still be typed by hand). The plugin can't tell a gap left on purpose from one left by accident: retire numbers on purpose with *Numbers never handed out*, or keep the retired device in NetBox (its number counts as used while it exists). |
| Number scope | *Shared*: the number counts per text before it, so racks share one run (`AMS1-SW014-R01`, `AMS1-SW015-R02`). *Whole name*: each full name counts on its own (`AMS1-SW001-R01`, `AMS1-SW001-R02`). |
| Member suffix | Optional. An ending a name may have after the number, for members of a stack or cluster. `#` is one or more digits: with `-#`, `SW005-1` and `SW005-2` follow the rule `SW{n}`, both count as number 5 and keep their ending when suggested again. New names are suggested without the ending. |
| IP pattern | *From the primary IP address* only: a mask such as `*.*.*.N` (the octet marked N is the number) or a regular expression with one group, such as `\.([0-9]+)$`. |
| Enforcement | *Off*, *Warn* (default) or *Require*, see [Enforcement](#enforcement). |

The rule form shows only the number fields that apply to the number source
you pick.

## How names are filled in

"Device" below stands for a virtual machine or a rack too.

- A new device saved without a name gets the name of its rule: in the web
  UI, through the REST API and in CSV imports (see the
  [REST API](api.md) page for the limits of CSV import).
- On the add form the name is grayed out and fills in once the rule has what
  it needs. The pencil button unlocks it so you can type your own name;
  pressing it again brings the rule's name back. The number is confirmed when
  you save: if someone took it in the meantime, the device gets the next free
  one.
- Editing never renames on its own. When you change what the name is built
  from, such as the rack, a *Suggest again* button appears. The device keeps
  its number while it stays in the same series, and one renamed by hand gets
  its earlier number back unless another device has taken it.
- A device without a name is named as soon as its rule has what it needs, for
  example when it gets the primary IP its number comes from.
- Names from before the rule count too, without regard to case, so the next
  number is right from day one.
- The change log entry of a device says when its name came from a rule.

## Enforcement

- *Off*: names are only suggested and filled in.
- *Warn* (default): any name is saved without a message. Names that don't
  follow the rule are listed on the rule page and in the naming report.
- *Require*: a new or changed name must follow the rule and may not reuse a
  number. This also covers NetBox's bulk rename, scripts and other plugins.
  Editing anything else on a device with an older name still works.

The rule page and the naming report list such names whatever the setting, so
*Off* and *Warn* work the same.

## Excluding objects

Some objects keep a name of their own, such as legacy gear or a vendor
appliance. Give them the tag `naming-excluded` (create it under
*Customization → Tags*; the slug is set with `exclude_tag`, see
[Configuration](configuration.md)). A tagged device, virtual
machine or rack is left out of every rule:

- any name is accepted, also under *Require*, and a missing name is not
  filled in;
- it is not flagged or listed as not following a rule, and is not renamed
  from a rule page or the report;
- the add form unlocks the name as soon as the tag is picked.

On the naming report, tick objects and press *Exclude Selected from
Naming*: NetBox's own bulk edit page opens with the tag filled in under
*Add tags*, and nothing changes until you apply it there. It needs
permission to change those objects, and with netbox-change-approval the
change waits for approval. When the tag doesn't exist yet, the report links
to creating it.

An excluded object's name still counts when numbers are handed out, so a
number it holds is not given to another object. The naming report lists
excluded objects in a group of their own. The tag can also be set in bulk
edit, CSV import and the REST API.

## Reserving names

*Reserve Names* on a rule page takes the next names of the rule before
their devices (or virtual machines, racks) exist in NetBox, for labels or an
order. Pick how many, the values the names are built from (such as the site
and rack; values the rule's conditions name only one of are filled in), and
optionally a day the reservation expires and a description. The rule page
lists the reserved names; *Release Selected* gives them back.

While a name is reserved, nobody else gets its number: not the add form,
not the API, not a name typed under *Require*. Saving an object with the
reserved name (type it into the name field) uses the reservation up. A
reservation that expires or is freed was never used, so its number goes
back to the series and is handed out again first, even with gap filling
off (like the number of a device that was never approved). A rule
without `{n}` has one name: while it is reserved, it is not filled in for
anyone. Rules that read the number from the IP can't reserve names.

## Preview

Under the template, the rule form shows what names look like
(`AMS1-SW###-[rack]`) and the names the rule would give the first ten of
its devices, and updates as you type. Pick a device in *Test with device* to
see the name it would get; the preview also says when the device doesn't
match the rule's conditions or another rule names it first. Nothing is
saved, reserved or renamed: the preview only shows the rule as the form has
it, before you save.

## Rule page and naming report

The rule page shows each series with its highest number and next name, and the
objects that don't follow the rule with the name they would get.

*Naming → Naming Report* covers all rules. For each kind of object it counts
the names that don't follow their rule, objects without a name, objects no
rule names, excluded ones and names that follow. It looks at up to 5000
objects of a kind and lists the first 100 of a group. Only objects you may
view are counted, and rules you may not view are not named.

On both pages, tick objects and press *Rename Selected to Suggested Names* to see old and new names. Confirming sends them through NetBox's own
import, so permissions, the change log and approvals work as for any bulk
edit. NetBox's import needs permission to **add and change** that kind of
object, so the button is shown only to users who have both.
