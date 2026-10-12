Sage Intacct Writer
=============

Writes data from Keboola input tables to Sage Intacct objects via the REST API.

**Table of Contents:**

<!-- TOC -->
* [Sage Intacct Writer](#sage-intacct-writer)
* [Functionality Notes](#functionality-notes)
* [Prerequisites](#prerequisites)
* [Features](#features)
* [Supported Endpoints](#supported-endpoints)
* [Configuration](#configuration)
  * [Authorization](#authorization)
  * [Row Configuration](#row-configuration)
  * [Endpoint](#endpoint)
  * [Write Mode](#write-mode)
  * [Key Field](#key-field)
  * [Field Mapping](#field-mapping)
  * [Batch Size](#batch-size)
  * [Continue on Error](#continue-on-error)
  * [Debug Mode](#debug-mode)
  * [Development](#development)
* [Integration](#integration)
<!-- TOC -->

Functionality Notes
===================

The component reads an input table, maps columns to Sage Intacct object fields, and writes records using the Sage Intacct REST API v1. It supports creating new records (in batches) and updating existing records by key.

Prerequisites
=============

- A Sage Intacct account with a Web Services license.
- A registered OAuth application - [Sage documentation](https://developer.sage.com/intacct/docs/1/sage-intacct-rest-api/get-started/quick-start)
- The application authorized in your Intacct instance - [Documentation](https://www.intacct.com/ia/docs/en_US/help_action/Company/Company_setup/Company_Information/Security/company-authorized-client-applications.htm)
- A Web Services user created in your Intacct instance - [Documentation](https://www.intacct.com/ia/docs/en_US/help_action/Administration/Users/web-services-only-users.htm)

Features
========

| **Feature**             | **Description**                                          |
|-------------------------|----------------------------------------------------------|
| Generic UI Form         | Dynamic UI form with endpoint and field auto-loading.    |
| Client Credentials Auth | OAuth2 client credentials flow with username.            |
| Batch Writing           | Creates records in configurable batches (up to 500).     |
| Field Mapping           | Maps input table columns to Sage Intacct object fields.  |
| Per-Record Error Handling | Reports individual record failures without aborting.   |

Supported Endpoints
===================

All writable Sage Intacct objects are supported. The list of available endpoints is loaded dynamically from the Sage Intacct model API. If you need additional endpoints, please submit your request to [ideas.keboola.com](https://ideas.keboola.com/).

Configuration
=============

Authorization
-------------
The root configuration holds credentials shared across all rows.

- **Client ID** — Your Sage Intacct application Client ID (stored encrypted).
- **Client Secret** — Your Sage Intacct application Client Secret (stored encrypted).
- **Username** — The user to authenticate as, in the format `userId@companyId`.
- **Entity** — (Optional) The entity context for all requests. Select from the dynamic list or leave blank to use the default entity for the access token. Use the **Load entities** button in the row configuration to populate available options.

Row Configuration
-----------------
Each configuration row defines one write operation to one Sage Intacct object.

Endpoint
--------
The Sage Intacct object to write to (e.g., `accounts-receivable/customer`). Use the **Re-load endpoints** dropdown to load available objects from the API.

Write Mode
----------
- **Create** — insert new records via batch POST.
- **Update** — modify existing records by key via PATCH.

Key Field
---------
Required for update mode. The Sage Intacct field used as the record identifier (e.g., `key`, `id`). Available fields are loaded dynamically after selecting an endpoint.

Field Mapping
-------------
Maps input table columns to Sage Intacct fields. Use **Re-load Mapping** to populate the table from the selected endpoint — existing rows are preserved. Supports nested fields using dot notation (e.g., `contactInfo.email1`).

Batch Size
----------
Number of records to send per API request. Range: 1–500, default: 100.

Continue on Error
-----------------
When enabled, records that fail to write are not treated as fatal errors. Instead, the component logs the failure and writes the failed records (along with the error message) to an output table `failed_records`. The job continues processing the remaining records. When disabled (default), any failed record causes the entire job to fail immediately.

Debug Mode
----------
Enables verbose logging for troubleshooting.

Development
-----------

To customize the local data folder path, replace the `CUSTOM_FOLDER` placeholder with your desired path in the `docker-compose.yml` file:

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
    volumes:
      - ./:/code
      - ./CUSTOM_FOLDER:/data
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Clone this repository, initialize the workspace, and run the component using the following
commands:

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
git clone https://github.com/keboola/component-sage-intacct-writer component-sage-intacct-writer
cd component-sage-intacct-writer
docker-compose build
docker-compose run --rm dev
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Run the test suite and perform lint checks using this command:

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
docker-compose run --rm test
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Integration
===========

For details about deployment and integration with Keboola, refer to the
[deployment section of the developer
documentation](https://developers.keboola.com/extend/component/deployment/).
