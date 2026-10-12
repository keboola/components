# BigCommerce Extractor
This extractor downloads data about brands, customers, orders and products in your store.

**Table of contents:**

[TOC]

<!-- ## Functionality notes -->

## Prerequisites
You must create a V2/V3 API access token with read-only OAuth scope and find your API path. Both can be accomplished by folowing [this guide](https://support.bigcommerce.com/s/article/Store-API-Accounts?language=en_US#creating).

<!-- ## Features

| **Feature**             | **Note**                                      |
|-------------------------|-----------------------------------------------|
| Generic UI form         | Dynamic UI form                               |
| Row Based configuration | Allows structuring the configuration in rows. |
| oAuth                   | oAuth authentication enabled                  |
| Incremental loading     | Allows fetching data in new increments.       |
| Backfill mode           | Support for seamless backfill setup.          |
| Date range filter       | Specify date range.                           |
 -->

## Supported endpoints
- `v2/orders` and `v2/orders/{order_id}/products`
- `v3/customers`
- `v3/catalog/brands`
- `v3/catalog/products`

If you need more endpoints, please submit [a feature request](https://keboola.atlassian.net/servicedesk/customer/portal/3/group/4/create/41)

## Configuration

### Global configuraiton
 - API Path (api_path) - [REQ] Your API base path. (See [Prerequisites](#prerequisites) for instructions on how to obtain it.)
 - Access Token (#access_token) - [REQ] Your API access token. (See [Prerequisites](#prerequisites) for instructions on how to obtain it.)

### Row configuration
 - Endpoints (endpoints) - [REQ] Select the data you wish to download. This must be either of these:
    - **Brands** to download [data about brands](https://developer.bigcommerce.com/api-reference/c2610608c20c8-get-all-brands#response-body).
    - **Customers** to download [data about customers](https://developer.bigcommerce.com/api-reference/761ec193054b6-get-all-customers#response-body).
    - **Orders** to download [data about orders](https://developer.bigcommerce.com/api-reference/82f91b58d0c98-get-all-orders#response-body) and [their products](https://developer.bigcommerce.com/api-reference/3b4dfef625708-list-order-products#response-body).
    - **Products** to download [data about products](https://developer.bigcommerce.com/api-reference/4101d472a814d-get-all-products#response-body) (in your entire catalogue).
 - Sync Options (sync_options) [OPT] - Options pertaining only to time bound data extraction:
    - Date From (date_from) - [REQ] Date from which data is downloaded (i.e. only data last modified after this are downloaded). Either date in `YYYY-MM-DD` format or dateparser string i.e. `5 days ago`, `1 month ago`, `yesterday`, etc. You can also set this as `last run`, which will fetch data from the last run of the component; if no previous successful run exists, all data up to specified Date To will be downloaded.
    - Date To (date_to) - [REQ] Date to which data is downloaded (i.e. only data last modified before this are downloaded). Either date in `YYYY-MM-DD` format or dateparser string i.e. `5 days ago`, `1 week ago`, `today`, etc.
 - Destination (destination) - [REQ] Options specifying how to save extracted data into Keboola Storage:
    - Load Type (load_type) - [REQ] If Full load is used, the destination table will be overwritten every run. If Incremental load is used, data will be upserted into the destination table.

### Sample Configuration
This sample configuration will download orders and their products modified after the last component run up to now, and upsert the resultant data into the Keboola Storage tables called `orders` and `order_products` respectively.
```json
{
  "#access_token": "CENSORED",
  "api_path": "https://api.bigcommerce.com/stores/CENSORED/v3/",
  "endpoints": "orders",
  "sync_options": {
    "date_from": "last run",
    "date_to": "now"
  },
  "destination": {
    "load_type": "incremental_load"
  }
}
```

## Output
The output of each configuration row is 1 to N tables with hardcoded name(s) as specified below for each case of the Endpoints row configuration option. Tables are **not** created if they would end up empty.

<!-- List of tables, foreign keys, schema. -->
### Brands
Brands are extracted as a table called `brands` that contains all [the fields the API provides](https://developer.bigcommerce.com/api-reference/c2610608c20c8-get-all-brands#response-body) flattened as columns (with the underscore `_` used as a separator).

The primary key is composed of only the column `id`.

### Customers
Customers are extracted as a table called `customers` that contains all [the fields the API provides](https://developer.bigcommerce.com/api-reference/761ec193054b6-get-all-customers#response-body) flattened as columns (with the underscore `_` used as a separator).

The primary key is composed of only the column `id`.

### Orders
Orders (from the entire catalogue) are extracted as a table called `orders` that contains all [the fields the API provides](https://developer.bigcommerce.com/api-reference/82f91b58d0c98-get-all-orders#response-body) flattened as columns (with the underscore `_` used as a separator) as well as their Order Products as a table called `order_products` (also with [all the fields the API provides](https://developer.bigcommerce.com/api-reference/3b4dfef625708-list-order-products#response-body) and flattened).

The primary key is composed of only the column `id` for the table `orders` and of the combination of columns `id` and `order_id` for the table `order_products`.

### Products
Products (from the entire catalogue) are extracted as a table called `products` that contains all [the fields the API provides](https://developer.bigcommerce.com/api-reference/4101d472a814d-get-all-products#response-body) flattened as columns (with the underscore `_` used as a separator).

The primary key is composed of only the column `id`.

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