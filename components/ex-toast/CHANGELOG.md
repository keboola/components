# Changelog

## Unreleased

- Add endpoints ported from `keboola/component-toast` PR #20: `menu_items` (with `menu_items_optionGroups` and `menu_items_images`), `sales_categories`, `void_reasons`, `break_types`, `employees`, `jobs`, `time_entries`, and `payments` (note: `employees_jobReferences` uses composite primary key `["guid", "employees_guid"]` so shared jobs across employees are not overwritten).
- Paginate all `config/v2` and `labor/v1` list endpoints (including `dining_options`) using the `Toast-Next-Page-Token` header and `pageToken` query parameter, with bounded restart-from-page-1 retries on HTTP 409 and per-page/total item logging per restaurant.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
