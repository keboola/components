TryFi Extractor
=============

Keboola extractor component for retrieving pet tracking and activity data from TryFi GPS dog collar API.

**Table of Contents:**

[TOC]

Overview
========

TryFi is a GPS dog collar system that tracks pet location, activity, and health metrics. This extractor component allows you to extract data from TryFi's API into Keboola Storage for analysis and integration with other data sources.

**Note:** TryFi does not provide official public API documentation. This component uses the GraphQL API that powers TryFi's mobile applications. API behavior may change without notice.

Prerequisites
=============

- Active TryFi account
- Registered pets with TryFi collars
- TryFi account credentials (email and password)

Features
========

| **Feature**             | **Description**                                                          |
|-------------------------|--------------------------------------------------------------------------|
| Pet Information         | Extract comprehensive pet profiles and device status                      |
| Daily Activity Data     | Retrieve daily activity metrics including steps, distance, and rest       |
| Position History        | Access GPS coordinates and location tracking data                         |
| Incremental Loading     | Efficiently sync only new records since last extraction                   |
| Connection Testing      | Built-in validation for API credentials                                   |
| Date Range Filter       | Specify custom date ranges for activity and position data                 |

Supported Data Types
====================

### Pet Information
Complete pet profiles with breed details, weight, birth date, home location, device/collar ID, and activity goals.

### Activity Summary (Current)
Real-time summary statistics for daily, weekly, and monthly periods including total steps, step goals, and total distance.

### Activity History (Historical)
Day-by-day activity records for a configurable lookback period (up to ~90 days) with daily steps, goals, and distances.

Configuration
=============

### Authentication

**Username** (required)
- Your TryFi account email address

**Password** (required)
- Your TryFi account password (securely encrypted with `#` prefix)

### Extraction Settings

**Extraction Type** (required)
- `Pet Information` - Extract complete pet profiles
- `Activity Summary (Current)` - Extract current daily/weekly/monthly summaries
- `Activity History` - Extract historical daily records

**Days to Retrieve** (for activity history only)
- Number of days of historical data to retrieve (1-90 days)
- Default: 30 days

**Incremental Loading**
- Enable to use incremental mode (updates based on primary keys)
- Works with all extraction types

**Debug Mode**
- Enable verbose logging for troubleshooting

Output
======

Data is extracted to Keboola Storage in the `out.c-tryfi` bucket with the following tables:

### pets
Pet information with columns for pet ID, name, breed, weight, device status, home location, etc.
Primary key: `pet_id`

### activity
Current activity summaries (daily/weekly/monthly) with steps, goals, and distances.
Primary keys: `pet_id`, `period`

### activity_history
Historical daily activity records with date, steps, goals, and distances.
Primary keys: `pet_id`, `date`

All tables include an `extracted_at` timestamp and proper data types for analytics.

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
git clone https://github.com/keboola/ex-tryfi.git ex-tryfi
cd ex-tryfi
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
