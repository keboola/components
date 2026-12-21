This component imports data from selected tables or results from arbitrary SQL queries from the [Firebird](http://www.firebirdsql.org/) database. It connects to the database, executes your queries, and stores the results in Keboola Connection Storage.

To configure this extractor, you need to 

- provide database credentials, and 
- have a connection to the database you want to read, preferably [secure](https://help.keboola.com/extractors/database/#connecting-to-database).

Incremental load is optional.
