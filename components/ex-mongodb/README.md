# MongoDB extractor

> Docker application for exporting data from MongoDB. Basically, it's a simple wrapper of mongoexport command, which exports data from specified database and collection. Then those data are processed by php-csvmap.

## Configuration

The configuration `config.json` contains following properties in `parameters` key:
- `db` - object (required): Configuration of the connection.
    - `protocol` - string (optional): One of `mongodb` (default), `mongodb+srv` or `custom_uri`.
    - **Additional parameters if `protocol` = `custom_uri`**:
        - `uri` - string:
            - [MongoDB Connection String](https://docs.mongodb.com/manual/reference/connection-string/)
            - Eg. `mongodb://user@localhost,localhost:27018,localhost:27019/db?replicaSet=test&ssl=true`.
            - The password must not be a part of URI. It must be encrypted in `#password` item.
        - `#password` - string (required): Password for user specified in `uri`.
    - **Additional parameters if `protocol` = `mongodb` or `mongodb+srv`**:
        - `host` - string (required):
            - If `protocol` = `mongodb`, then value is hostname of MongoDB server.
            - If `protocol` = `mongodb+srv`, then value is [DNS Seedlist Connection Format](https://docs.mongodb.com/manual/reference/connection-string/#dns-seedlist-connection-format).
        - `port` - string (optional): Server port (default port is `27017`).
        - `database` - string (required):  Database to connect to.
        - `authenticationDatabase` - string (optional): [Authentication database](https://docs.mongodb.com/manual/reference/program/mongo/#authentication-options) for `user`.
        - `authenticationMechanism` - enum (optional): SASL mechanism passed to `mongoexport --authenticationMechanism`. One of `SCRAM-SHA-1`, `SCRAM-SHA-256`, `MONGODB-X509`, `GSSAPI`, `PLAIN`, `MONGODB-AWS`. Required for Azure Cosmos DB (set to `SCRAM-SHA-256`); leave unset against vanilla MongoDB so the driver negotiates. Cannot be used with `custom_uri` — embed `authMechanism=` in the URI itself instead.
        - `user` - string (optional): User with correct access rights.
        - `#password` - string (optional): Password for given `user`. Both or none of couple `user` and `#password` must be specified.
        - `ssh` - object (optional): Settings for SSH tunnel.
            - `enabled` - bool (required):  Enables SSH tunnel.
            - `sshHost` - string (required): IP address or hostname of SSH server.
            - `sshPort` - integer (optional): SSH server port (default port is `22`).
            - `localPort` - integer (required): SSH tunnel local port in Docker container (default `33006`).
            - `user` - string (optional): SSH user (default same as `db.user`).
            - `compression`  - bool (optional): Enables SSH tunnel compression (default `false`).
            - `keys` - object (optional): SSH keys.
                - `public` - string (optional): Public SSH key.
                - `#private` - string (optional): Private SSH key.
    - `ssl` - object (optional): Settings for TLS/SSL connection.
        - `enabled` - bool (optional): Enables TLS/SSL connection.
        - `ca` - string (optional): Certificate of the certificate authority (PEM).
        - `cert` - string (optional): Client certificate (PEM). Used only together with `#key`.
        - `#key` - string (optional): Private key of the client certificate (PEM). Used only together with `cert`.
        - `cipher` - string (optional): Accepted for backward compatibility, currently not used.
        - `verifyServerCert` - bool (optional): Accepted for backward compatibility (default `true`), currently not used.
- `quiet` - boolean (optional): Default `false`, pass `--quiet` to `mongoexport` command to hide logs. It should help with `Failed: EOF` problem, [read more](https://stackoverflow.com/a/39122219).
- `exports` - object[] (required): [Exports configuration](https://help.keboola.com/components/extractors/database/mongodb/#configure-exports).
    - `enabled` - boolean (optional): Default `true`.
    - `id` - scalar (required): Internal `id` of the export.
    - `name` - string (required): Name of the output CSV file.
    - `collection` - string (required): Represents the collection name in your MongoDB database.
    - `query`- string (optional):
        - JSON string specifying a query which limits documents data in exported data.
        - Must be specified in a [strict format](https://help.keboola.com/components/extractors/database/mongodb/#strict-format).
    - `incremental` - boolean (optional): Enables [Incremental Loading](https://help.keboola.com/storage/tables/#incremental-loading). Default `false`.
    - `incrementalFetchingColumn` - string (optional): Name of column for [Incremental Fetching](https://help.keboola.com/components/extractors/database/#incremental-fetching)
    - `incrementalFetchingLookback` - string or number (optional): How far to look back before the stored last fetched value on the next incremental fetch, so documents that became visible only after the previous run (write/replication lag, timestamp order differs from insert order) are not skipped.
        - Date column (`ISODate` state): a duration, a number with a unit of `seconds`, `minutes`, `hours`, `days` or `weeks`, e.g. `"300 seconds"`, `"5 minutes"`, `"2 days"`, `"1 hour 30 minutes"`.
        - Numeric column (integer, double or `Decimal128` state): a number, e.g. `100` or `"0.5"`. Decimal values are subtracted exactly.
        - The value is always subtracted from the stored value: a sign or a trailing `ago` is ignored, so `"5 minutes"`, `"-5 minutes"` and `"5 minutes ago"` mean the same.
        - Other column types (e.g. `ObjectId`), a number for a date column or a duration for a numeric column fail with a user error. The first run (no state yet) fetches everything and ignores the lookback.
        - The saved state stays the real maximum value, so the next run starts from it again.
        - Requires `incrementalFetchingColumn`. Cannot be combined with `limit`: with a `limit` the saved state is the last exported document, so a lookback would move the state backwards and the export would never reach newer documents.
        - The lookback re-reads overlapping documents on purpose. It pays off with `incremental: true` and a primary key in the `mapping`, where the re-read documents are updated in Storage. With a full load it only widens the exported slice. With `incremental: true` and no primary key, the re-read documents are appended as duplicates.
        - It replaces `incrementalFetchingOverlap` (seconds) of an unreleased version; a configuration with `incrementalFetchingOverlap` fails with an error that asks to rename it.
    - `sort`- string (optional):
        - JSON string specifying the order of documents in exported data.
        - Must be specified in a [strict format](https://help.keboola.com/components/extractors/database/mongodb/#strict-format).
    - `limit`- string (optional): Limits the number of exported documents.
    - `mode` - enum (optional)
        - `mapping` (default) - Values are exported using specified `mapping`, [read more](https://help.keboola.com/components/extractors/database/mongodb/#configure-mapping).
        - `raw` - Documents are exported as plain JSON strings, [read more](https://help.keboola.com/components/extractors/database/mongodb/#raw-export-mode).
    - `mapping` - string - required for `mode` = `mapping`, [read more](https://help.keboola.com/components/extractors/database/mongodb/#configure-mapping).
    - `includeParentInPK` - boolean (optional): Default `false`
        - Intended for `mapping` mode and ignored in `raw` mode.
        - If `false`
            - PK of sub-document depends ONLY on sub-document content,
            - ... so same PK is generated for sub-documents with same content, but from different parent document
            - this is legacy/default behaviour
        - If `true`
            - PK of sub-document depends on content AND hash of parent document
            - ... so different PK is generated for sub-documents with same content, but from different parent document
            - this is new behaviour, the UI automatically turns it on for new configs

### Protocol

#### mongodb://

When `parameters.db.protocol` is not defined or is set to `mongodb`, then extractor connects to single MongoDB node.

```json
{
  "parameters": {
    "db": {
      "host": "127.0.0.1",
      "port": 27017,
      "database": "test",
      "user": "username",
      "#password": "password"
    },
    "exports": "..."
  }
}
```

#### mongodb+srv://

When `parameters.db.protocol` = `mongodb+srv`, then extractor connects to
MongoDB cluster using [DNS Seedlist Connection Format](https://docs.mongodb.com/manual/reference/connection-string/#dns-seedlist-connection-format).

```json
{
  "parameters": {
    "db": {
      "protocol": "mongodb+srv",
      "host": "mongodb.cluster.local",
      "database": "test",
      "user": "username",
      "#password": "password"
    },
    "exports": "..."
  }
}
```

#### Custom URI

When `parameters.db.protocol` = `custom_uri`, then extractor connects to URI defined in `parameters.db.uri`:
- The password is not a part of URI, but it must be encrypted in `#password` item.
- `host`, `port`, `database`, `authenticationDatabase` are included in `uri` and must not be defined in separate items.
- Custom URI cannot be used with SSH tunnel.

```json
{
  "parameters": {
    "db": {
      "protocol": "custom_uri",
      "uri": "mongodb://user@localhost,localhost:27018,localhost:27019/db?replicaSet=test&ssl=true",
      "#password": "password"
    },
    "exports": "..."
  }
}
```

### Example
```json
{
  "parameters": {
    "db": {
      "host": "127.0.0.1",
      "port": 27017,
      "database": "test",
      "user": "username",
      "#password": "password",
      "ssh": {
        "enabled": true,
        "sshHost": "mongodb",
        "sshPort": 22,
        "user": "root",
        "keys": {
          "public": "ssh-rsa ...your public key...",
          "private": "-----BEGIN RSA PRIVATE KEY-----\n...your private key...\n-----END RSA PRIVATE KEY-----\n"
        }
      }
    },
    "exports": [
      {
        "name": "bronx-bakeries-westchester",
        "collection": "restaurants",
        "query": "{borough: \"Bronx\", \"address.street\": \"Westchester Avenue\"}",
        "incremental": true,
        "mapping": {
          "_id.$oid": {
            "type": "column",
            "mapping": {
              "destination": "id",
              "primaryKey": true
            }
          },
          "name": "name",
          "address": {
            "type": "table",
            "destination": "bakeries-coords",
            "parentKey": {
              "destination": "bakeries_id"
            },
            "tableMapping": {
              "coord.0": "w",
              "coord.1": "n",
              "zipcode": {
                "type": "column",
                "mapping": {
                  "destination": "zipcode",
                  "primaryKey": true
                }
              },
              "street": "street"
            }
          }
        }
      }
    ]
  }
}
```

### Extended JSON values

`mongoexport` writes [relaxed Extended JSON](https://www.mongodb.com/docs/manual/reference/mongodb-extended-json/),
in which most numeric BSON types become plain JSON numbers - but some values stay wrapped in a
type object:

- `Decimal128` is **always** wrapped, eg. `{"$numberDecimal": "150.00"}`, because JSON has no decimal type,
- a `double` that is `NaN` or `Infinity` is wrapped as `{"$numberDouble": "NaN"}`.

In `mapping` mode these are unwrapped to a plain value before the mapping is applied, so a plain
mapping key works no matter which of the two shapes a given document uses:

```json
{
  "amount": "amount"
}
```

That also covers collections where the same field is a plain number in some documents and a
`Decimal128` in others - a case that previously failed with
`Cannot write data into column: (object) array('$numberDecimal' => ...)`.

Decimal values are kept as strings, so precision and trailing zeros survive: `150.00` stays
`150.00` and is not rounded to a `double`.

Mapping keys written with the type suffix keep working - `amount.$numberDecimal`,
`amount.$numberLong`, `amount.$numberInt` and `amount.$numberDouble` are all stripped down to
`amount` and produce the same column as before.

Other Extended JSON types are **not** unwrapped and are still mapped through their full path:
`_id.$oid`, `date.$date`, `binary.$binary.base64`.

The unwrapping happens **before** the mapping is applied, so every mapping style sees a plain
scalar rather than the wrapper object. Two styles behaved differently before this was introduced:
a column with `"forceType": true` used to receive the JSON-encoded wrapper
(`{"$numberDecimal":"150.00"}`) and now receives `150.00`, and a `"type": "table"` mapping pointed
at such a field now receives a scalar instead of a one-key sub-document.

`Decimal128` columns can also be used for incremental fetching. The last fetched value is stored
in `state.json` as `NumberDecimal("783.028")`, the same way dates are stored as `ISODate(...)` and
object ids as `ObjectId(...)`, and is turned back into a `Decimal128` when the next query is built.

`raw` mode is unaffected - documents are written out exactly as `mongoexport` produced them.

## Output

After successful extraction there are several CSV files, which contains exported data. First output
file is named after `name` parameter in export configuration. Other files are named after destination
parameter in mapping section.

Also, there is manifest file for each of the export.

## Development
 
Clone this repository and init the workspace with following command:

```
git clone https://github.com/keboola/ex-mongodb.git
cd ex-mongodb
cp .env.dist .env
docker compose build #On M1 Mac build image: "DOCKER_DEFAULT_PLATFORM=linux/amd64 docker compose build"
docker compose run --rm dev composer install --no-scripts
```

Run the test suite using this command:

```
docker compose run --rm dev composer tests
```
 
# Integration

For information about deployment and integration with KBC, please refer to the [deployment section of developers documentation](https://developers.keboola.com/extend/component/deployment/) 

## License

MIT licensed, see [LICENSE](./LICENSE) file.
