You only need to select the source currency. The name of the output table will be automatically generated (in.c-keboola-ex-currency-XXX.rates). 

The output table contains the following columns:

- id – primary key of the table
- date – date for which the rate is valid in YYYY-MM-DD format
- fromCurrency ('USD', 'EUR', or 'GBP', depending on what you select)
- toCurrency – code of the destination currency
- rate – exchange rate
- source – always 'ECB'

The reference rates are usually updated around 16:00 CET on **every working day**, except on TARGET closing days. They are based on a regular daily concertation procedure between central banks across Europe, which normally takes place at 14:15 CET.
