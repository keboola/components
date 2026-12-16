# A TLS-first endpoint in front of the plain test SQL Server: it behaves like a server with TDS 8.0 strict
# encryption (TLS before any TDS traffic), which SQL Server on Linux cannot enable itself.
FROM alpine:3.20

RUN apk add --no-cache socat

COPY tests/ssl-certs/mssql.crt /certs/mssql.crt
COPY tests/ssl-certs/mssql.key /certs/mssql.key

CMD ["socat", "OPENSSL-LISTEN:1433,reuseaddr,fork,cert=/certs/mssql.crt,key=/certs/mssql.key,verify=0", "TCP:mssql:1433"]
