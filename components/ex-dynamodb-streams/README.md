
=============

**Table of contents:**

[TOC]

Functionality notes
===================

Fetches data from DynamoDB Streams and uses statefile to fetch data in increments. 
This is useful when used with Keboola orchestrations.


Prerequisites
=============

1. Access Key ID
2. Secret Access Key

You can find more info on how to get these in [AWS documentation](https://docs.aws.amazon.com/powershell/latest/userguide/pstools-appendix-sign-up.html).

Configuration
=============

## Dynamo Streams Extractor
 - Access Key ID (accessKeyId) - [REQ] Access Key ID for account authorized to access Streams in row configuration. Obtained using the steps explained  <a href='https://docs.aws.amazon.com/general/latest/gr/aws-sec-cred-types.html'>here</a>
 - Secret Access Key (#secretAccessKey) - [REQ] Secret access Key ID for account authorized to access Streams in row configuration. Obtained using the steps explained  <a href='https://docs.aws.amazon.com/general/latest/gr/aws-sec-cred-types.html'>here</a>
 - Region Name (regionName) - [REQ] AWS account Region Name
 - Maximum Runtime (minutes) (maxRuntime) - [OPT] When maximum runtime is reached the component will not continue to fetch data from the next shard.


## Dynamo Streams Extractor Row Configuration
 - Table Name (table) - [REQ] DynamoDB Table Name
 - Attributes (attributes) - [OPT] Comma separated list of attributes


Sample Configuration
=============
```json
{
    "parameters": {
        "table": "customers",
        "attributes": "id,country,firstname,lastname",
        "accessKeyId": "ZZZZZZZZZZZZZZZZZZZ",
        "#secretAccessKey": "XXXXXXXXXX",
        "regionName": "eu-central-1",
        "maxRuntime": 1
    }
}
```

Output
======

Outputs all tables in row configuration. When parameter attributes is set, only fetches
attributes that are specified along with technical columns, which are:
- **_event_name** - specifies CREATE, UPDATE, REMOVE event type
- **_sequence_number** - sequence number of the record
- **_shard_id** - ID of the shard the record is stored in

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