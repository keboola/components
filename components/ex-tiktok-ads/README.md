TikTok Ads Extractor
=============

TikTok is a video-sharing focused social networking service.

This component enables users to extract integrated TikTok Ad reports and TikTok Shop GMV Max reports into Keboola.


The component uses the TikTok API v1.3 and supports:
- [Integrated synchronous reports](https://ads.tiktok.com/marketing_api/docs?id=1740302848100353) (`BASIC`, `AUDIENCE`, `PLAYABLE_MATERIAL`, `CATALOG`)
- [GMV Max reports](https://business-api.tiktok.com/portal/docs?id=1824721673497601) (`GMV_MAX`), with store discovery via [GMV Max Store List](https://business-api.tiktok.com/portal/docs?id=1822001044479041)

Currently filtering is not supported.

**Table of contents:**

[TOC]


Configuration
=============

## Row Configuration
 - Advertiser ID (advertiser_id) - [REQ] Specifies ad account for which the report will be downloaded. Multiple ad accounts should be input as a comma separated list. If left empty all ad accounts will be downloaded.
 - Report Settings (report_settings) - [REQ] report settings is a dictionary containing the following items:
   - Report type (report_type) - [REQ] Select one of the available report types (`BASIC`, `AUDIENCE`, `PLAYABLE_MATERIAL`, `CATALOG`, or `GMV_MAX`). See the <a href='https://ads.tiktok.com/gateway/docs/index?identify_key=2b9b4278e47b275f36e7c39a4af4ba067d088e031d5f5fe45d381559ac89ba48&language=ENGLISH&doc_id=1701890951192578'>integrated report documentation</a> or <a href='https://business-api.tiktok.com/portal/docs?id=1824721673497601'>GMV Max report documentation</a>.
   - Service type (service_type) - [REQ for integrated reports; ignored for `GMV_MAX`] Select one of the service types described in the <a href='https://ads.tiktok.com/marketing_api/docs?id=1740302848100353'>documentation</a>
   - Data Level (data_level) - [OPT; ignored for `GMV_MAX`] Select one of the data level types described in the <a href='https://ads.tiktok.com/marketing_api/docs?id=1740302848100353'>documentation</a>. Use NOT_DEFINED if you do not need the data level, e.g. with the report type PLAYABLE_MATERIAL
   - Store IDs (store_ids) - [OPT; `GMV_MAX` only] List of TikTok Shop store IDs to fetch GMV Max reports for. If left empty, the component automatically discovers stores via `/open_api/v1.3/gmv_max/store/list/` and skips stores where `is_gmv_max_available` is `false`. The component makes one report request per store (TikTok API limit).
   - Dimensions (dimensions) - [REQ] Comma separated list of dimensions to use for the report (at most 3 dimensions for `GMV_MAX`), find supported dimensions in the <a href='https://ads.tiktok.com/marketing_api/docs?id=1738864835805186'>integrated report</a> or <a href='https://business-api.tiktok.com/portal/docs?id=1824721673497601'>GMV Max</a> documentation
   - Metrics (metrics) - [REQ] Comma separated list of metrics to use for the report (at most 100 metrics for `GMV_MAX`), find supported metrics in the <a href='https://ads.tiktok.com/marketing_api/docs?id=1738864835805186'>integrated report</a> or <a href='https://business-api.tiktok.com/portal/docs?id=1824721673497601'>GMV Max</a> documentation
   - Date From (date_from) - [REQ] Start date of the report. Either date in YYYY-MM-DD format or dateparser string i.e. 5 days ago, 1 month ago, yesterday, etc.
   - Date to (date_to) - [REQ] End date of the report. Either date in YYYY-MM-DD format or dateparser string i.e. 5 days ago, 1 month ago, yesterday, etc.
 - Destination (destination) - [REQ] destination is a dictionary containing the following items:
   - Storage Table Name (output_table_name) - [REQ] Name of the table stored in Storage.
   - Incremental Load (incremental) - [REQ] If incremental load is turned on, the table will be updated instead of rewritten. Tables with a primary key will have rows updated, tables without a primary key will have rows appended.

### GMV Max Notes and Limits
- `report_type: "GMV_MAX"` uses `GET /open_api/v1.3/gmv_max/report/get/` and ignores `service_type` and `data_level`.
- Output tables include `ex_advertiser_id` and `ex_store_id` in both columns and the primary key (`["ex_advertiser_id", "ex_store_id", ...dimensions]`).
- Up to 3 dimensions and 100 metrics are allowed per request.
- Date ranges are automatically split into inclusive chunks: 1 day when `stat_time_hour` is requested, 30 days when `stat_time_day` is requested, and 365 days otherwise.
- The TikTok OAuth app and configuration authorization must have permissions for the GMV Max endpoints. If TikTok returns a permission/scope error, re-authorize the configuration after ensuring the app has GMV Max scopes enabled.


Sample Configuration
=============
```json
{
    "parameters": {
        "#access_token": "SECRET_VALUE",
        "destination": {
            "incremental": true,
            "output_table_name": "basic report"
        },
        "advertiser_id": "",
        "report_settings": {
            "data_level": "AUCTION_CAMPAIGN",
            "metrics": "spend,cpc,cpm,impressions,clicks,ctr,reach,cost_per_1000_reached,conversion,cost_per_conversion,conversion_rate,real_time_conversion,real_time_cost_per_conversion,real_time_conversion_rate,result,cost_per_result,result_rate,real_time_result,real_time_cost_per_result,real_time_result_rate,secondary_goal_result,cost_per_secondary_goal_result,secondary_goal_result_rate",
            "date_from": "2 weeks ago",
            "date_to": "now",
            "dimensions": "campaign_id, stat_time_day",
            "report_type": "BASIC",
            "service_type": "AUCTION"
        }
    },
    "action": "run",
    "authorization": {
        "oauth_api": {
            "id": "OAUTH_API_ID",
            "credentials": {
                "id": "main",
                "authorizedFor": "Myself",
                "creator": {
                    "id": "1234",
                    "description": "me@keboola.com"
                },
                "created": "2016-01-31 00:13:30",
                "#data": "{\"data\": {\"access_token\" : \"SECRET_VALUE\",\"advertiser_ids\":[SECRET_VALUE]}}",
                "oauthVersion": "2.0",
                "appKey": "SECRET_VALUE",
                "#appSecret": "SECRET_VALUE"
            }
        }
    }
}
```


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