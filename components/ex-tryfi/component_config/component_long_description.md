# TryFi Extractor

Extract pet tracking and activity data from TryFi GPS dog collar API.

## Features

- **Pet Information**: Extract comprehensive pet profiles including breed, weight, device status, and home location
- **Activity Summary**: Current daily, weekly, and monthly activity summaries with steps, goals, and distances
- **Activity History**: Historical daily activity records for up to 90 days
- **Incremental Loading**: Support for incremental data extraction with primary key-based updates
- **Connection Testing**: Built-in connection validation to verify API credentials

## Supported Data Types

### Pet Information
Complete pet profiles with breed details, weight, birth date, home location, device/collar ID, and activity goals.

### Activity Summary (Current)
Real-time summary statistics for daily, weekly, and monthly periods including total steps, step goals, and total distance.

### Activity History (Historical)
Day-by-day activity records for a configurable lookback period (up to ~90 days) with daily steps, goals, and distances.

## Requirements

- Active TryFi account with registered pets
- TryFi account credentials (email and password)

## Configuration

1. Enter your TryFi account email
2. Enter your account password (securely encrypted)
3. Test the connection to verify credentials
4. Select the extraction type:
   - **Pet Information** - One-time or periodic pet profile extraction
   - **Activity Summary** - Current period summaries (daily/weekly/monthly)
   - **Activity History** - Historical daily records with configurable days limit
5. For Activity History: Set the number of days to retrieve (1-90)
6. Enable incremental loading if desired (updates based on primary keys)

## Output

Data is extracted to Keboola Storage in the `out.c-tryfi` bucket:
- `pets` - Pet information table with primary key on `pet_id`
- `activity` - Current activity summaries with primary keys on `pet_id` and `period`
- `activity_history` - Historical daily activity with primary keys on `pet_id` and `date`

All tables include proper data types (STRING, INTEGER, FLOAT, DATE, TIMESTAMP) for analytics.

## Notes

TryFi does not provide official public API documentation. This extractor uses the GraphQL API interface that powers the TryFi mobile applications. API behavior may change without notice.