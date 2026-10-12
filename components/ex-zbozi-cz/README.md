# Zboží.cz API Extractor

This datasource component supports extracting 3 types of reports per configuration row for given Shop ID and time period from the [Zboží.cz API](https://api.zbozi.cz):
 - aggregated shop statistics,
 - shop statistics by item categories or
 - shop item statistics.

**Table of contents:**

[TOC]

<!-- Functionality notes
=================== -->

## Prerequisites
Most of the API methods require user authentication. The user authentication consists of a pair of a shop id (ID provozovny) and a generated API key (API klíč). Both of these credentials can be obtained from the [Zboží.cz Admin interface](https://admin.zbozi.cz).

## Supported endpoints
- GET `v1/shop/statistics/aggregated` - This endpoint is used to download [aggregated shop statistics](https://api.zbozi.cz/#/statistics/get_v1_shop_statistics_aggregated).
- GET `v1/shop/statistics/category` - This endpoint is used to download [shop statistics by category](https://api.zbozi.cz/#/statistics/get_v1_shop_statistics_category).
- GET `v1/shop/statistics/item` - This endpoint is used to check whether the item statistics report queue is full and whether the requested reports are ready to download.
- POST `v1/shop/statistics/item` - This endpoint is used to make the item statistics report request.
- GET `v1/shop/statistics/item/csv` - This endpoint is used to download the requested [item statistics report](https://api.zbozi.cz/#/statistics/get_v1_shop_statistics_item_csv).

If you need more endpoints, please submit your request to
[ideas.keboola.com](https://ideas.keboola.com/)

## Configuration

### Global configuraiton
 - API key (#api_key) - [REQ] API key (API klíč)
 - Shop ID (shop_id) - [REQ] Shop ID (ID provozovny).


### Row configuration
 - Report type (report_type) - [REQ] Which report type you want to extract.
 - Period start (period_start) - [REQ] Period start specification used to request the report. This can be formatted in various different ways (e.g. `2022-05-17 15:30:12`, `2 days ago`, `yesterday` and other formats supported by the [dateparser library](https://dateparser.readthedocs.io/en/latest/)). Has to be less than 400 days old. It is rounded down to previous midnight (including) in CET.
 - Period end (period_end) - [REQ] Period start specification used to request the report. This can be formatted in various different ways (e.g. `2022-05-17 15:30:12`, `2 days ago`, `yesterday` and other formats supported by the [dateparser library](https://dateparser.readthedocs.io/en/latest/)). Has to be less than 400 days old. It is rounded up to next midnight (excluding) in CET.
 - Granularity (granularity) - [REQ] What granularity should be used for the time dimension. This must be either of these:
    - `daily` to download a report with daily granularity,
    - `monthly` to download a report with monthly granularity or
    - `hourly` to download a report with hourly granularity. **NOTE** Available only for `Aggregated Shop Statistics` report
    - `entire_period` to extract the entire specified period as one report. **NOTE** Available only for `Shop by category statistics` or `shop item statistics` reports
    

### Sample Configuration
This sample configuration will download item statistics for both yesterday and the day before that, and combine them together into a single output table as specified in the section below.
```json
{
    "parameters": {
        "#api_key": "SECRET_VALUE",
        "shop_id": 42,
        "report_type": "shop_item_statistics",
        "period_start": "2 days ago",
        "period_end": "1 day ago",
        "granularity": "daily",
    }
}
```

## Output
No matter what kind of report is being extracted, the output of each configuration row is one table with a hardcoded name. Incremental loading is always enabled.

<!-- List of tables, foreign keys, schema. -->
### Aggregated shop statistics
Aggregated shop statistics are extracted as a table called `shop_aggregated_stats` that contains all the fields [the JSON schema](https://api.zbozi.cz/#/statistics/get_v1_shop_statistics_aggregated) the API specifies flattned as columns (with the underscore `_` used as a separator), and one new columns `granularity` that contains the used granularity (same as in user configuration). The field/column `startTimestamp` that originally contains the starts of the given time periods as [Unix time](https://en.wikipedia.org/wiki/Unix_time) is translated into [ISO 8601](https://en.wikipedia.org/wiki/ISO_8601) encoded date and time strings.

The primary key is composed of these two columns: `startTimestamp`, and `granularity`.

### Shop statistics by category
Shop item statistics are extracted as a table called `shop_stats_by_category` that contains all the fields [the JSON schema](https://api.zbozi.cz/#/statistics/get_v1_shop_statistics_category) the API specifies flattned as columns (with the underscore `_` used as a separator), and two new columns `timestampFrom` and `timestampTo` that contain [ISO 8601](https://en.wikipedia.org/wiki/ISO_8601) encoded date and time strings of the start and end of the period of each report.

Unless `entire_period` granularity is specified, these will be [CET](https://en.wikipedia.org/wiki/Central_European_Time) or [CEST](https://en.wikipedia.org/wiki/Central_European_Summer_Time) midnights (for each day if the `daily` granularity is used). If `monthly` granularity is specified, these will be such midnights at the start of each month.

The primary key is composed of these three columns: `categoryId`, `timestampFrom` and `timestampTo`.

### Shop item statistics
Shop item statistics are extracted as a table called `shop_item_stats` that contains all the columns [the CSV schema](https://api.zbozi.cz/#/statistics/get_v1_shop_statistics_item_csv) the API specifies, and two new columns `timestampFrom` and `timestampTo` that contain [ISO 8601](https://en.wikipedia.org/wiki/ISO_8601) encoded date and time strings of the start and end of the period of each report.

Unless `entire_period` granularity is specified, these will be [CET](https://en.wikipedia.org/wiki/Central_European_Time) or [CEST](https://en.wikipedia.org/wiki/Central_European_Summer_Time) midnights (for each day if the `daily` granularity is used). If `monthly` granularity is specified, these will be such midnights at the start of each month.

The primary key is composed of these three columns: `itemId`, `timestampFrom` and `timestampTo`.

## Development

If required, change local data folder (the `CUSTOM_FOLDER` placeholder) path to your custom path in
the `docker-compose.yml` file:

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
    volumes:
      - ./:/code
      - ./CUSTOM_FOLDER:/data
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Clone this repository, init the workspace and run the component with following command:

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
docker-compose build
docker-compose run --rm dev
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Run the test suite and lint check using this command:

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
docker-compose run --rm test
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

## Integration

For information about deployment and integration with KBC, please refer to the
[deployment section of developers documentation](https://developers.keboola.com/extend/component/deployment/)