Twinzo Writer writes data to Twinzo instance.

Authentication is done using Authorization endpoint which needs following fields:

 - Client
 - Login
 - Password
 - API key

You can select multiple tables as an input authenticated with the same credentials and API key.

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