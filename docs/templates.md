# Templates

Literal text, the number and values of the device in braces. The rule form
links to a reference page in NetBox (*All values and filters*) with the
same lists as below.

| Part | Gives |
| --- | --- |
| `SW-` | the text as written |
| `{n}` | the number, padded to the rule's digits |
| `{a-z}`, `{A-Z}` | the number as one letter instead, `a` (1) to `z` (26), in lower or upper case. A template has one counter at most: `{n}`, `{a-z}` or `{A-Z}` |
| `{site.name}`, `{site.slug}`, `{site.facility}` | values of the device's site |
| `{location.name}`, `{rack.name}`, `{tenant.slug}`, `{platform.name}` | values of other objects the device is in or has |
| `{role.name}`, `{role.parent.name}` | the role, or its parent (Switch for Switch / Access) |
| `{device_type.model}`, `{manufacturer.name}` | the hardware |
| `{region.name}`, `{site_group.slug}` | the site's region or group (`parent` works here too) |
| `{site.cf.code}`, `{cf.code}` | a custom field of the site, or of the device itself |
| `{device.serial}`, `{device.asset_tag}` | the device's own values |
| `{{`, `}}` | the characters { and } |

Virtual machines have `{site.…}`, `{region.…}`, `{site_group.…}`,
`{cluster.name}`, `{cluster_type.slug}`, `{cluster_group.slug}`,
`{role.…}`, `{vm_type.slug}`, `{tenant.…}`, `{platform.…}` and
`{vm.serial}`. Racks have `{site.…}`, `{region.…}`, `{site_group.…}`,
`{location.…}`, `{role.…}` (the rack role), `{rack_type.model}`,
`{manufacturer.…}`, `{tenant.…}` and `{rack.facility_id}`,
`{rack.serial}`, `{rack.asset_tag}`. The reference page has a list per
kind.

Filters change a value, from left to right: `{site.name|first:2|upper}`. To apply one to the
whole name instead, put it in the rule's *Filters for the whole name*.

| Filter | Description |
| --- | --- |
| `upper`, `lower` | changes case |
| `first:N`, `last:N` | keeps the first or last N characters |
| `ascii` | removes accents (Zürich → Zurich) |
| `alnum` | keeps only letters and digits |
| `nospace` | removes spaces |
| `replace:old:new` | replaces text (`replace: :-`; leave `new` out to remove) |
| `default:X` | X if the value is empty |
| `before:X`, `after:X` | adds X before or after the value, only when there is one (`{rack.name\|before:-}`) |
| `optional` | leaves the part out when it is empty |

A value that is empty and not `optional` (or `default`) makes the name wait,
like the rule's *Required values* fields: under the name the device form shows the
rule, what names look like (`AMS1-SW###-[Rack]`) and what it still waits
for. A device saved
without that value is saved without a name, unless the rule refuses names
that don't fit. Virtual machines and racks can't be saved without a name, so
for them the missing value is an error until it is set (or a name is typed).

## Examples

| Devices | Template | Applies to |
| --- | --- | --- |
| Switches, with the rack | `{site.slug\|upper}-SW{n}-{rack.name}` | `AMS1-SW014-R01` |
| The same, rack optional | `{site.slug\|upper}-SW{n}{rack.name\|before:-\|optional}` | `AMS1-SW015`, `AMS1-SW016-R02` |
| Codes cut from names | `{region.name\|first:2\|upper}{site.name\|first:3\|upper}{role.parent.name\|first:3\|upper}{n}` | `NEAMSSWI001` (Netherlands, Amsterdam, Switch) |
| A tagged group (tag `lab`) | `LAB-{device_type.model}-{n}` | `LAB-C9300-001` |
| Printers, 4 digits | `{site.slug\|upper}-PRN{n}` | `AMS1-PRN0001` |
| Numbered by IP | `{site.slug}-sw{n}`, mask `*.*.*.N` | `ams1-sw006` for 10.0.0.6 |
| Virtual machines per cluster | `{cluster.name\|upper}-VM{n}` | `PROD-VM001` |
| Racks per site, 2 digits | `{site.slug\|upper}-R{n}` | `AMS1-R01` |
| Devices per rack, by letter | `{rack.name}{a-z}` | `R07a`, `R07b`, `R12a` |

Devices, virtual machines and racks count separately: a rack named
`AMS1-R01` doesn't take number 1 from devices named `AMS1-R…`. Racks can't
take their number from an IP (they have none).
