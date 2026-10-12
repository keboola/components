
=============

Twinzo Writer writes data to Twinzo instance.

**Table of contents:**

[TOC]

Functionality notes
===================
This component is currently in development.

Prerequisites
=============

Authentication is done using Authorization endpoint which needs following fields:

- Client
- Login
- Password
- API key

You can find out how to obtain these in [Twinzo Documentation](https://twinzo.eu/slides/slide/api-keys-59).

You can select multiple tables as an input authenticated with the same credentials and API key.


Configuration
=============

## Writer configuration
 - Client (client) - [REQ] Twinzo instance Client Name
 - Login (login) - [REQ] Twinzo instance Login 
 - Password (#password) - [REQ] 
 - API key (#api_key) - [REQ] You can find more info about Twinzo API keys [here](href='https://twinzo.eu/slides/slide/api-keys-59').

## Writer row configuration
 - Writer Type (writer_type) - [REQ] Only sensors are supported at the moment. If you need more endpoints, please submit your request to
[ideas.keboola.com](https://ideas.keboola.com/)


Sample Configuration
=============
```json
{
    "parameters": {
        "client": "FIREHOUSE",
        "login": "Keboola",
        "#password": "SECRET_VALUE",
        "#api_key": "SECRET_VALUE",
        "writer_type": "sensors"
    },
    "action": "run"
}
```

### Sensors data

Endpoint /v3.0/sensors/batch is used to send sensor data in batches.
If the sensor does not exist, the component will create it using v3.0/sensors endpoint.

The input table for sensors has to have the following columns:

 - timestamp: Unix 13 chars format
 - quantity: Quantity of the value, for example "Temperature" or "Humidity" 
 - value: The value of the measurement, can be both in or string.
 - unit: The unit of measurement, for example "°C" or "%"
 - datatype: Datatype of the measurement, please refer to [Twinzo API docs](https://api.twinzo.eu/swagger/ui/index#!/Sensors/Sensors_PostSensorsData) for more information
about supported Datatypes.
 - value_ok: Can be true or false. This can help to identify reaching a certain threshold for a sensor.
 - login: Login name of the sensor.


Development
-----------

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

Integration
===========

For information about deployment and integration with KBC, please refer to the
[deployment section of developers documentation](https://developers.keboola.com/extend/component/deployment/)