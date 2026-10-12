
Takes all tables in `in/tables/` and removes specified columns in specified tables. Result is moved to `out/tables/` All
other tables that are not specified or columns that are not specified are moved unchanged.

Files folder `in/files` is moved unchanged.

Manifest files are respected and transferred / modified as well.

**Table of contents:**

[TOC]

## Configuration

list table names in `table_mapping` and list columns to remove, all others are kept

```
"table_mapping": {
      "test.csv": [
        "Location",
        "Type"
      ]
    }
```

**NOTE**: Simple `*` wildcard is supported at the end of table name, e.g.:

```
"table_mapping": {
      "test*": [
        "Location",
        "Type"
      ]
    }
```

The above will remove columns `"Location", "Type"` in table `test.csv`.

### Sample configuration

```json
{
  "definition": {
    "component": "kds-team.processor-drop-columns"
  },
  "parameters": {
    "table_mapping": {
      "test*": [
        "Location",
        "Type"
      ]
    }
  }
}
```
