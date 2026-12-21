This component loads CSV files from an FTP server and stores them in Keboola Connection Storage. Supported communication protocols are FTP, FTPS and SFTP. The extractor can download a single file or multiple files using a wildcard specified by the [GLOB syntax](https://en.wikipedia.org/wiki/Glob_(programming)). 
Additional features, such as decompressing files from archive or loading only files added since the last run, are also available.

To configure this extractor, you need to have credentials (including port and protocol) for the FTP server.

Incremental load is optional.
