FROM php:8.2-cli-trixie

ARG SNOWFLAKE_ODBC_VERSION=4.4.0
ARG SNOWFLAKE_ODBC_SHA256=0e72714c9e0c15f3c77c968a141b1bb6176340e737f239dcd04e184263310e7d
ARG SNOWFLAKE_SNOWSQL_VERSION=1.4.0
# Full 40-char fingerprint of the Snowflake signing key for ODBC 4.4.0 (key id
# 3C98F63C9292CE02); trixie's debsig-verify resolves the policy dir by full fingerprint.
# SnowSQL is still signed by the previous key, hence the separate ARG.
ARG SNOWFLAKE_ODBC_GPG_KEY=6C983AB7AFE2E5951C6C47B13C98F63C9292CE02
ARG SNOWFLAKE_SNOWSQL_GPG_KEY=2A3149C82551A34A
ENV COMPOSER_ALLOW_SUPERUSER=1
ENV DEBIAN_FRONTEND=noninteractive
ENV TMPDIR=/opt/snowsqltempdir

RUN mkdir -p /opt/snowsqltempdir

# Install dependencies
RUN apt-get update \
  && apt-get install unzip git unixodbc unixodbc-dev odbcinst libpq-dev debsig-verify libicu-dev -y

RUN docker-php-ext-configure intl \
    && docker-php-ext-install intl

# Install PHP ODBC extension
# https://github.com/docker-library/php/issues/103
RUN set -x \
    && docker-php-source extract \
    && cd /usr/src/php/ext/odbc \
    && phpize \
    && sed -ri 's@^ *test +"\$PHP_.*" *= *"no" *&& *PHP_.*=yes *$@#&@g' configure \
    && ./configure --with-unixODBC=shared,/usr \
    && docker-php-ext-install odbc \
    && docker-php-source delete

# Snowflake download + verify package
COPY driver/snowflake-policy.pol /etc/debsig/policies/$SNOWFLAKE_ODBC_GPG_KEY/generic.pol
# The platform runs the container as a non-root user, so the directory is created first: COPY --chmod would give
# it 0644 too and only root could read the file (the driver then ignores it and adds its error trace to messages).
RUN mkdir -p -m 0755 /etc/snowflake
COPY --chmod=0644 driver/sf.odbc.ini /etc/snowflake/sf.odbc.ini
ENV SF_ODBC_INI=/etc/snowflake/sf.odbc.ini
RUN setpriv --reuid=1000 --regid=1000 --clear-groups test -r "$SF_ODBC_INI"
ADD https://github.com/snowflakedb/drivers/releases/download/snowflake-odbc/$SNOWFLAKE_ODBC_VERSION/snowflake-odbc-$SNOWFLAKE_ODBC_VERSION.x86_64.deb /tmp/snowflake-odbc.deb
ADD https://sfc-repo.azure.snowflakecomputing.com/snowsql/bootstrap/1.3/linux_x86_64/snowsql-$SNOWFLAKE_SNOWSQL_VERSION-linux_x86_64.bash /usr/bin/snowsql-linux_x86_64.bash
ADD https://sfc-repo.azure.snowflakecomputing.com/snowsql/bootstrap/1.3/linux_x86_64/snowsql-$SNOWFLAKE_SNOWSQL_VERSION-linux_x86_64.bash.sig /tmp/snowsql-linux_x86_64.bash.sig

# Snowflake - charset settings
ENV LANG=en_US.UTF-8
ENV LC_ALL=C.UTF-8

# Snowflake's signing keys from Snowflake's repository; the keyservers are only a fallback (they fail often)
ADD https://sfc-repo.snowflakecomputing.com/odbc/Snowkey-2A3149C82551A34A-gpg /tmp/snowflake-gpg-2A3149C82551A34A.asc
ADD https://sfc-repo.snowflakecomputing.com/odbc/Snowkey-3C98F63C9292CE02-gpg /tmp/snowflake-gpg-3C98F63C9292CE02.asc
RUN mkdir -p ~/.gnupg \
    && chmod 700 ~/.gnupg \
    && echo "disable-ipv6" >> ~/.gnupg/dirmngr.conf \
    && mkdir -p /etc/gnupg \
    && echo "allow-weak-digest-algos" >> /etc/gnupg/gpg.conf \
    && mkdir -p /usr/share/debsig/keyrings/$SNOWFLAKE_ODBC_GPG_KEY \
    && if ! gpg --import /tmp/snowflake-gpg-3C98F63C9292CE02.asc; then \
        gpg --keyserver hkp://keyserver.ubuntu.com --recv-keys $SNOWFLAKE_ODBC_GPG_KEY;  \
    fi \
    && if ! gpg --import /tmp/snowflake-gpg-2A3149C82551A34A.asc; then \
        gpg --keyserver hkp://keyserver.ubuntu.com --recv-keys $SNOWFLAKE_SNOWSQL_GPG_KEY;  \
    fi \
    && gpg --export $SNOWFLAKE_ODBC_GPG_KEY > /usr/share/debsig/keyrings/$SNOWFLAKE_ODBC_GPG_KEY/debsig.gpg \
    && echo "$SNOWFLAKE_ODBC_SHA256  /tmp/snowflake-odbc.deb" | sha256sum -c - \
    && debsig-verify /tmp/snowflake-odbc.deb \
    && gpg --verify /tmp/snowsql-linux_x86_64.bash.sig /usr/bin/snowsql-linux_x86_64.bash \
    && gpg --batch --delete-key --yes $SNOWFLAKE_ODBC_GPG_KEY \
    && gpg --batch --delete-key --yes $SNOWFLAKE_SNOWSQL_GPG_KEY \
    && dpkg -i /tmp/snowflake-odbc.deb \
    && test -f /usr/lib64/snowflake/odbc/lib/libsfodbc.so \
    && ! ldd /usr/lib64/snowflake/odbc/lib/libsfodbc.so | grep 'not found' \
    && SNOWSQL_DEST=/usr/bin SNOWSQL_LOGIN_SHELL=~/.profile bash /usr/bin/snowsql-linux_x86_64.bash \
    && rm /tmp/snowflake-odbc.deb

RUN cat <<EOF > /etc/odbcinst.ini
[ODBC Drivers]
SnowflakeDSIIDriver=Installed

[SnowflakeDSIIDriver]
APILevel=1
ConnectFunctions=YYY
Description=Snowflake DSII
Driver=/usr/lib64/snowflake/odbc/lib/libsfodbc.so
DriverODBCVer=03.80
SQLLevel=1
EOF

RUN snowsql -v $SNOWFLAKE_SNOWSQL_VERSION

# Install composer
RUN cd \
  && curl -sS https://getcomposer.org/installer | php \
  && ln -s /root/composer.phar /usr/local/bin/composer

ADD . /code
WORKDIR /code

RUN echo "memory_limit = -1" >> /usr/local/etc/php/conf.d/php.ini
RUN echo "date.timezone = \"Europe/Prague\"" >> /usr/local/etc/php/conf.d/php.ini
RUN composer install --no-interaction

CMD ["php", "./src/run.php"]
