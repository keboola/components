Find and Replace
=============

Process files and tables by finding strings and replacing them with other strings. 

Files/tables are specified using the file name parameter, files that are not specified are moved to the out/tables or in/tables without processing. 

**Table of contents:**

[TOC]


Configuration
=============

 - File name/pattern (file_name) - [REQ] Exact file/table name in in/tables or in/files. Could also be wildcard ex. *.csv will get all csv files
 - Replace Dictionary (replace_dict) - [REQ] dictionary with key value pairs. Keys being strings that should be replaced and values are the corresponding strings that should be the replacements


Sample Configuration
=============
```json
{
  "parameters": {
    "file_name": "*",
    "replace_dict": {
      "replace"  : "replaced",
      "to" : "replaced_TO",
      "Umbrella" : "Umbrella_Replaced"
    }
  },
  "action":"run"
}

```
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
git clone https://bitbucket.org/kds_consulting_team/kds-team.processor-find-and-replace/src/master/ kds-team.processor-find-and-replace
cd kds-team.processor-find-and-replace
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
