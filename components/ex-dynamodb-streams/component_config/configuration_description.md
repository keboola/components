### Dynamo Streams Extractor
 - Access Key ID (accessKeyId) - [OPT] Access Key ID for account authorized to access Streams in row configuration. Obtained using the steps explained  <a href='https://docs.aws.amazon.com/general/latest/gr/aws-sec-cred-types.html'>here</a>
 - Secret Access Key (#secretAccessKey) - [OPT] Secret access Key ID for account authorized to access Streams in row configuration. Obtained using the steps explained  <a href='https://docs.aws.amazon.com/general/latest/gr/aws-sec-cred-types.html'>here</a>
 - Region Name (regionName) - [OPT] AWS account Region Name
 - Maximum Runtime (minutes) (maxRuntime) - [OPT] When maximum runtime is reached the component will not continue to fetch data from the next shard.


### Dynamo Streams Extractor Row Configuration
 - Table Name (table) - [OPT] DynamoDB Table Name
 - Attributes (attributes) - [OPT] Comma separated list of attributes
