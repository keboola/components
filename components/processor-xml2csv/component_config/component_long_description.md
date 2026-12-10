Convert XML files to CSV. Automatically flattens the structure, creating multiple tables. It works with namespaces and attributes.

- The conversion is executed as follows: XML -> JSON -> CSV to allow additional JSON parser features
- Allows defining additional fields like row number, file name. 
- Force attributes to be always converted to array
- Define custom mapping to control the output table structure and define primary keys  - in the same way as the [Generic Extractor mapping](https://developers.keboola.com/extend/generic-extractor/configuration/config/mappings/)
