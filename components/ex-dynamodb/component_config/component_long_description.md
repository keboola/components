This component fetches data from the [Amazon DynamoDB](https://aws.amazon.com/dynamodb/) database. 

Data fetching is done using a Scan method. Optionally, you can use a `dateFilter` to filter documents which will be downloaded.

The extractor must be configured [manually](https://github.com/keboola/dynamodb-extractor/blob/master/CONFIG.md). To configure it, you must be familiar with JSON.
