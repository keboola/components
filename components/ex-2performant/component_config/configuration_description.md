#### Input

A configuration of 3 mandatory parameters is required. A sample configuration of the component can be found in [component's repository](https://github.com/keboola/components/tree/main/components/ex-2performant/component_config/sample-config).

- username (`username`) - a username used to login to 2performant;
- password (`#password`) - a password associated with username;
- month delta (`monthsBack`) - a positive integer marking the amount of months for which to download commissions;
- incremental load (`incremental`) - a boolean marking, whether incremental load should be used.

#### Output

A table with commissions returned by the API. Table is loaded incrementally with column `id` used as primary key.