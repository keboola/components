This is an extractor that can extract either one of these 3 types of reports per configuration row for given Shop ID, granularity and time period from the [Zboží.cz API](https://api.zbozi.cz):
 - aggregated shop statistics,
 - shop statisitcs by item categories or
 - shop item statisitcs.

Most of the API methods require user authentication. The user authentication consists of the pair of a shop id (ID provozovny) and a generated API key (API klíč). Both of these credentials can be obtained from the [Zboží.cz Admin interface](https://admin.zbozi.cz).