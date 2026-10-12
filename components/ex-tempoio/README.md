# Tempo.io extractor

Tempo Timesheets is a popular time tracking and reporting solution designed for teams using Jira, a project management and issue tracking platform.
## Configuration

This is a component that retrieves data from the Tempo API. The required parameters include the API token and a list of datasets to export.

If specified, the script can also apply filters to limit the data retrieved from the API. The supported filters include a time range, project IDs, and issue IDs.
### Parameters

API Token and Datasets parameters are required.

- **API Token**
    - **type:** required
    - **configuration name:** `#api_token`
    - **description:** You can get one in Tempo > Settings, under Data Access > API integration.
- **Datasets**
    - **type:** required
    - **configuration name:** `datasets`
    - **note:** If you'd like to download issues_changelogs or comments dataset, issues must be selected as well.
    - **description:** An array of objects that will be downloaded. Possible values include worklogs, teams, and team_members.
- **Sync options**
    - **type:** optional
    - **configuration name:** `sync_options`
    - **description:** An object that allows you to filter the data being downloaded based on certain criteria. 
      - **The available filter criteria are:**
        - **updated_from:** Specifies the date range since when the data will be downloaded. Can be specified absolutely (e.g. 2020-01-01) or relatively (e.g. 2 months ago).
        - **use_additional_filters:** Specifies the additional fields to be included in the data.
        - **additional_filters:** Specifies the additional fields to be included in the data.
          - **project_id:** Filters the data to only include issues from a specific project.
          - **issue_id:** Filters the data to only include a specific issue.
- **Destination**
    - **type:** optional
    - **configuration name:** `destination`
    - **description:** Contains `incremental` key that specifies the load type back to storage. By default, it is set to false which means a full load.
## Development
 
This example contains runnable container with simple unittest. For local testing it is useful to include `data` folder in the root
and use docker-compose commands to run the container or execute tests. 

If required, change local data folder (the `CUSTOM_FOLDER` placeholder) path to your custom path:
```yaml
    volumes:
      - ./:/code
      - ./CUSTOM_FOLDER:/data
```

Clone this repository, init the workspace and run the component with following command:

```
git clone https://bitbucket.org:kds_consulting_team/kds-team.ex-tempoio my-new-component
cd my-new-component
docker-compose build
docker-compose run --rm dev
```

Run the test suite and lint check using this command:

```
docker-compose run --rm test
```