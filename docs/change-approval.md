# With netbox-change-approval

Naming rules are ordinary NetBox objects, so changes to them need approval
like changes to any other object. A new device is written at once by
change-approval (marked pending), so it gets its name and number right
away; a rename waits for approval. While the request is open the number
counts as used. If the request is rejected, withdrawn, sent back or expires,
the device is removed and its number goes back to the series: the next
device gets it, even with gap filling off and even when later numbers were
handed out meanwhile. Above the changes, the change request
page says whether the name was filled in by the rule, follows it, or
doesn't (and what the rule suggests). The plugin's own records (numbers handed out, names
given) are never gated.
