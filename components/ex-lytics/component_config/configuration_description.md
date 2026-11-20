## Parameters
* **Token** (required): Your Lytics API token.
* **Incremental mode** (required): Set to true to load 
[incrementally](https://developers.keboola.com/extend/generic-extractor/incremental/) into Storage.

**NOTE** that this extractor fetches only default fields from the `User` endpoint. The scope of the extractor might 
be extended by altering the JSON configuration and following [Generic Extractor tutorial](https://developers.keboola.com/extend/generic-extractor/tutorial/).   

To add a new string field add following to the `mapping` section: `"new_field_name": "result_field_name"`

Where `new_field_name` is field name as seen in the API response and `result_field_name` is the name of the result column.
