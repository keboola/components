# MiBook

Extractor for obtaining booking data from Traveltek Travelfusion Booking API https://mib.fusionapi.traveltek.net

First the component calls the API using the "getbookings" method to fetch booking IDs within a specified time window, storing the outcomes in the "bookings" output table. 

Later, the component calls API with "getportfolio" method to retrieve details for each booking ID obtained in the preceding step, saving this information across four portfolio tables.


# Configuration

**Sync Mode**
- Full Sync downloads all data from the source every run
- Incremental Sync downloads data created or updated in a specified time range

**Load Type**
- Full load - destination table will be overwritten every run.
- Incremental load - data will be upserted into the destination table. Tables with a primary key will have rows updated, tables without a primary key will have rows appended.

# Output

There are 5 output tables:

### bookings

Contains basic info for all bookings for given parameters.

### booking_portfolio

Contains bookings details

### booking_portfolio_costing

Contains costings for bookings. Linked to booking_portfolio by booking_portfolio_id

### booking_portfolio_passengers

Contains passengers for bookings. Linked to booking_portfolio by booking_portfolio_id

### booking_portfolio_notes

Contains notes for bookings. Linked to booking_portfolio by booking_portfolio_id


Development
-----------

If required, change local data folder (the `CUSTOM_FOLDER` placeholder) path to
your custom path in the `docker-compose.yml` file:

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
    volumes:
      - ./:/code
      - ./CUSTOM_FOLDER:/data
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Clone this repository, init the workspace and run the component with following
command:

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
git clone https://Pepa-K@bitbucket.org/kds_consulting_team/kds-team.ex-mibook.git kds-team.ex-mibook
cd kds-team.ex-mibook
docker-compose build
docker-compose run --rm dev
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Run the test suite and lint check using this command:

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
docker-compose run --rm test
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Integration
===========

For information about deployment and integration with KBC, please refer to the
[deployment section of developers
documentation](https://developers.keboola.com/extend/component/deployment/)
