The component provides an email mailbox and monitors it for incoming CSV files in message attachments. It imports the data to Keboola Connection. It can also be used instead of repeated manual imports of CSV files.

When running, the extractor imports all emails received since its previous run. It is useful to set up the extractor in a scheduled orchestration. If there is more than one email attachment they will be imported into separate tables.

To configure this extractor, you need to have one or more CSV files ready to be sent to the generated email address.

Incremental load is optional.
