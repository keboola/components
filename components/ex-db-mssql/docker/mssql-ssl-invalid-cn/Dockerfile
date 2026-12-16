ARG MSSQL_VERSION=2022

FROM mcr.microsoft.com/mssql/server:${MSSQL_VERSION}-latest

USER root

COPY tests/ssl-certs/mssql-invalidCn.crt /var/opt/mssql/certs/mssql.crt
COPY tests/ssl-certs/mssql-invalidCn.key /var/opt/mssql/certs/mssql.key

RUN chown -R mssql /var/opt/mssql/certs && chmod 600 /var/opt/mssql/certs/mssql.crt /var/opt/mssql/certs/mssql.key

RUN apt-get update && apt-get install -y netcat

RUN /opt/mssql/bin/mssql-conf set network.tlscert /var/opt/mssql/certs/mssql.crt \
      && /opt/mssql/bin/mssql-conf set network.tlskey /var/opt/mssql/certs/mssql.key \
      && /opt/mssql/bin/mssql-conf set network.tlsprotocols 1.2 \
      && /opt/mssql/bin/mssql-conf set network.forceencryption 1
