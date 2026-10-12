# DataHub

Datahub application can be used to populate Keboola metadata into DataHub instance.
Please use the [DataHub template](https://help.keboola.com/templates/datahub/) which provides a one click setup.

The following information in mean mainly for maintainers of the component.


## Prerequisites

- Running DataHub instance (The instance must have all services including gms running.)
- Input tables are described in the Input section of this readme.

## Configuration

* Datahub Token (#datahub_token): Is used to authenticate.
* Server Address (server_address): Address of DataHub instance, must include http:// or https:// prefix.
* Jobs (jobs): Is used to select what jobs you want to process.
* Tags (tags): If "tags" job is selected, this is used to pick what tags are emitted.
* Deprecates in (deprecates_in): This option defines after how many days of no updates a dataset is tagged as "deprecated".
* Exclude dev branch data (exclude_dev_branch_data): If this option is enabled, the component does not emit dev branch data.


### Sample Configuration

```json
{
  "parameters": {
    "jobs": {
      "tags": true,
      "schema": true,
      "properties": true,
      "data_lineage": true
    },
    "tags": [
      "is_alias",
      "is_deprecated",
      "stage",
      "component_type"
    ],
    "deprecated_in": 90,
    "#datahub_token": "KBC::ProjectSecure::xxxxxxxx",
    "server_address": "http://datahub.keboola.com:8080",
    "exclude_dev_branch_data": true
  }
}

```

## Input

- Input tables must be set up using [DataHub template](https://help.keboola.com/templates/datahub/). 
- Required tables are:
    `table-level-metadata.csv` - is needed to process "tags", "schema" and "properties"
    `orchestrations_v2.csv`, `datajob.csv`, `dataset.csv` - is needed to process "data_lineage"
    

## Output

Outputs are stored in Datahub instance

## Development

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
git clone https://bitbucket.org/kds_consulting_team/kds-team.app-datahub/src/master/ kds-team.app-datahub
cd kds-team.app-datahub
docker-compose build
docker-compose run --rm dev
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Run the test suite and lint check using this command:

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
docker-compose run --rm test
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

## Integration

For information about deployment and integration with KBC, please refer to the
[deployment section of developers
documentation](https://developers.keboola.com/extend/component/deployment/)