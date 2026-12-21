This component loads a single or multiple CSV files from a single or multiple AWS S3 buckets and stores them in multiple tables in Keboola Connection Storage. 

Compared to the Simple AWS S3 extractor, this component offers extensive CSV postprocessing and its UI gives you more flexibility.

To configure this extractor, you need to have credentials for the S3 files you want to read.

Incremental load is optional.

Limitations: All files stored in [AWS Glacier](https://aws.amazon.com/glacier/) are ignored.
