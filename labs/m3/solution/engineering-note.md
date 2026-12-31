# Internal engineering note

## Request
Customer asked for a predictive AI dashboard. The need is a morning list of shipments that need attention.

## Technical finding
30 orders, 107 carrier events, 98 unique. 14 orders need attention: 5 missing scan, 5 partly delivered, 4 late. A repeated "delivered" event hid ORD-10010 and ORD-10025. Hubs write local time; cutting the offset moved ORD-10009 and ORD-10019 to the wrong list.

## Risk
One night of data. Hub clocks are not verified. The export arrives by hand; the owner of the export job is unknown. The queue order is my assumption until the customer watches a real morning.

## Owner
Me for the reconciliation. Product manager to decide whether the carrier connector is worth keeping.

## Next step
Get the export automatically, rerun on a real morning, and write the prediction note with the count of past late orders we would need.
