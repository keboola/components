# Changelog

## Unreleased

## 1.1.0

- Add `GMV_MAX` report type for TikTok Shop GMV Max reporting (`/open_api/v1.3/gmv_max/report/get/`) with automatic store discovery (`/open_api/v1.3/gmv_max/store/list/`), optional manual `store_ids` override, `loadStoreIds` sync action, automatic date-range chunking, and `ex_store_id` output/primary-key column. (CFTL-1156)
- Image builds again: apt reads the Debian archive; base image (`python:3.8.6-slim`) and Python 3.8.6 version unchanged. (CFTL-953)
