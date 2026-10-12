# Split Table Processor

- Takes all CSV files in `/data/in/tables` and converts them to [sliced tables](https://developers.keboola.com/extend/common-interface/folders/#sliced-tables).
- The default slice size is `500MB`, the number of rows per slice can also be configured.
- The approximate speed in Keboola Connection is `200 MB / s` (if `gzip` disabled).
- Manifest is created if needed. Original manifest's keys are preserved.
- Header from CSV table is moved to manifest's `columns` key if input table is not headless.
- CSV delimiter and enclosure are loaded from manifest if set.
- Files and already sliced tables are copied without change.

## Usage

It supports optional parameters:

- `mode` - enum (`bytes`, `rows`, `slices`), default `bytes`
- `bytesPerSlice` (`string`/`int`) - for `mode = bytes`, maximum size of the one slice in bytes before compression, default `500MB`
- `rowsPerSlice` (`int`) - for `mode = rows`, maximum rows in the one slice, default `1 000 000`
- `numberOfSlices` (`int`) - for `mode = slices`, fixed number of slices, default `60`
- `minBytesPerSlice` (`string`/`int`) - for `mode = slices`, minimum size of the one slice in bytes before compression, default `4MB`
- `gzip` (`bool`) - enable gzip compression, default `true`
- `gzipLevel` (`int`) - compression level, min `1` - the best speed), max `9` - the best compression, default `2`

## Environment

It automatically uses the `KBC_DATA_TYPE_SUPPORT` env variable to detect whether to add `columns` or `schema` field to the manifest when both are missing.

- If `KBC_DATA_TYPE_SUPPORT` has value `none` or is missing then it adds `columns`.
- If `KBC_DATA_TYPE_SUPPORT` has value `hint` then it adds `schema` without data types.
- If `KBC_DATA_TYPE_SUPPORT` has value `authoritative` then it adds `schema` with data types.

## Sample configurations

Default parameters (`500 MB` per slice, gzip enabled):

```json
{
  "definition": {
    "component": "keboola.processor-split-table"
  }
}
```

Bytes mode:

```json
{
  "definition": {
    "component": "keboola.processor-split-table"
  },
  "parameters": {
    "mode": "bytes",
    "bytesPerSlice": "100MB"
  }
}
```

Rows mode:
```json
{
  "definition": {
    "component": "keboola.processor-split-table"
  },
  "parameters": {
    "mode": "rows",
    "rowsPerSlice": 5000000
  }
}
```

Slices mode:
```json
{
  "definition": {
    "component": "keboola.processor-split-table"
  },
  "parameters": {
    "mode": "slices",
    "numberOfSlices": 30,
    "minBytesPerSlice": "10MB"
  }
}
```
