This component reads single or multiple tables from Keboola projects that are unrelated to your current project, or are from different regions. The data is then stored in a bucket in your current project. 

For sharing data within a single organization, use the [Shared Buckets](https://help.keboola.com/storage/buckets/sharing/) feature.

To configure this extractor, you need to have a [Storage API token](https://help.keboola.com/management/project/tokens/)  with read-only access to a **single bucket** of the project from which you want to import.

Incremental load is optional.
