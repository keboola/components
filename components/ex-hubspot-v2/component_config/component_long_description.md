Loads HubSpot CRM and marketing data into Storage: companies, contacts, deals, line items, products, quotes, tickets, owners, pipelines, contact lists, forms, campaigns, email events, marketing email statistics, and engagements (calls, emails, notes, meetings, tasks). For each CRM object you choose all properties, the base set, or your own list, and you can add associations between objects. Custom objects are supported too.

| Feature | Supported | Notes |
|---|---|---|
| Incremental fetch | Partly | CRM objects, engagements, custom objects and marketing email statistics, from a date: exact, relative (`5 days ago`) or `last run`. An object with about 10,000 or more changed records is fetched in full. Other data is always fetched in full. |
| Incremental load | Yes | The default. Tables with a primary key get their rows updated, tables without one get rows appended. Full load overwrites the table. |
| Deleted records | Partly | Archived companies, contacts, deals, line items, products, tickets, owners and custom objects, with full fetch only. |
| Custom data | Yes | Custom objects (Enterprise licence), all, base or your own list of properties, and associations between objects. |
| Authentication | — | Private app token. |
| Network | — | No setup needed. |
| Typed tables | No | |
| Development branches | Yes | The component only reads from HubSpot. |

Full fetch reads all records on every run and is the only mode that can include archived objects. Incremental fetch reads records from a date you set (exact, relative such as `5 days ago`, or `last run`) through HubSpot's [search API](https://developers.hubspot.com/docs/api/crm/search), which returns at most 10,000 results per search; an object with more changed records is fetched in full instead. Campaigns, contact lists, forms, email events, owners and pipelines are always fetched in full. Loading into Storage is incremental by default: tables with a primary key get their rows updated, tables without one get rows appended. Full load overwrites the table instead.

What you need before you start is in the [component's README](https://github.com/keboola/components/blob/main/components/ex-hubspot-v2/README.md#prerequisites).
