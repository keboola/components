FROM php:8.3-cli-trixie

ARG SNOWFLAKE_ODBC_VERSION=4.4.0
ARG SNOWFLAKE_ODBC_SHA256=0e72714c9e0c15f3c77c968a141b1bb6176340e737f239dcd04e184263310e7d
ARG SNOWFLAKE_ODBC_DRIVER_LIB=/usr/lib64/snowflake/odbc/lib/libsfodbc.so
ARG SNOWFLAKE_SNOWSQL_VERSION=1.4.0
# ODBC 4.x (GitHub release) is signed by key id 3C98F63C9292CE02; SnowSQL 1.4.0 is still
# signed by the previous key, hence the two separate ARGs. The ODBC one must stay the
# full 40-char fingerprint: trixie's debsig-verify resolves the policy and keyring
# dirs below by full issuer fingerprint, so a 16-char key id there breaks verification.
ARG SNOWFLAKE_ODBC_GPG_FINGERPRINT=6C983AB7AFE2E5951C6C47B13C98F63C9292CE02
ARG SNOWFLAKE_SNOWSQL_GPG_KEY_ID=2A3149C82551A34A
ARG COMPOSER_FLAGS="--prefer-dist --no-interaction"
ARG DEBIAN_FRONTEND=noninteractive
ENV COMPOSER_ALLOW_SUPERUSER 1
ENV COMPOSER_PROCESS_TIMEOUT 3600
ENV TMPDIR=/opt/snowsqltempdir

RUN mkdir -p /opt/snowsqltempdir

WORKDIR /code/

COPY docker/php-prod.ini /usr/local/etc/php/php.ini
COPY docker/composer-install.sh /tmp/composer-install.sh

RUN apt-get update && apt-get install -y \
        git \
        locales \
        unzip \
        unixodbc \
        unixodbc-dev \
        odbcinst \
        libpq-dev \
        debsig-verify \
        libicu-dev \
        dirmngr \
	&& rm -r /var/lib/apt/lists/* \
	&& sed -i 's/^# *\(en_US.UTF-8\)/\1/' /etc/locale.gen \
	&& locale-gen \
	&& chmod +x /tmp/composer-install.sh \
	&& /tmp/composer-install.sh

RUN docker-php-ext-configure intl \
    && docker-php-ext-install intl

# Snowflake ODBC
# https://github.com/docker-library/php/issues/103#issuecomment-353674490
RUN set -ex; \
    docker-php-source extract; \
    { \
        echo '# https://github.com/docker-library/php/issues/103#issuecomment-353674490'; \
        echo 'AC_DEFUN([PHP_ALWAYS_SHARED],[])dnl'; \
        echo; \
        cat /usr/src/php/ext/odbc/config.m4; \
    } > temp.m4; \
    mv temp.m4 /usr/src/php/ext/odbc/config.m4; \
    docker-php-ext-configure odbc --with-unixODBC=shared,/usr; \
    docker-php-ext-install odbc; \
    docker-php-source delete

#snowflake download + verify package
COPY docker/driver/snowflake-policy.pol /etc/debsig/policies/$SNOWFLAKE_ODBC_GPG_FINGERPRINT/generic.pol
# ODBC 4.x reads its settings from the file named by $SF_ODBC_INI
# The platform runs the container as a non-root user, so the directory is created first: COPY --chmod would give
# it 0644 too and only root could read the file (the driver then ignores it and adds its error trace to messages).
RUN mkdir -p -m 0755 /etc/snowflake
COPY --chmod=0644 docker/driver/sf.odbc.ini /etc/snowflake/sf.odbc.ini
ENV SF_ODBC_INI=/etc/snowflake/sf.odbc.ini
RUN setpriv --reuid=1000 --regid=1000 --clear-groups test -r "$SF_ODBC_INI"
ADD https://github.com/snowflakedb/drivers/releases/download/snowflake-odbc/$SNOWFLAKE_ODBC_VERSION/snowflake-odbc-$SNOWFLAKE_ODBC_VERSION.x86_64.deb /tmp/snowflake-odbc.deb
ADD https://sfc-repo.snowflakecomputing.com/snowsql/bootstrap/1.4/linux_x86_64/snowsql-$SNOWFLAKE_SNOWSQL_VERSION-linux_x86_64.bash /usr/bin/snowsql-linux_x86_64.bash
ADD https://sfc-repo.snowflakecomputing.com/snowsql/bootstrap/1.4/linux_x86_64/snowsql-$SNOWFLAKE_SNOWSQL_VERSION-linux_x86_64.bash.sig /tmp/snowsql-linux_x86_64.bash.sig

# snowflake - charset settings
ENV LANG en_US.UTF-8
ENV LC_ALL=C.UTF-8

# Snowflake's signing keys from Snowflake's repository; the keyservers are only a fallback (they fail often)
ADD https://sfc-repo.snowflakecomputing.com/odbc/Snowkey-2A3149C82551A34A-gpg /tmp/snowflake-gpg-2A3149C82551A34A.asc
ADD https://sfc-repo.snowflakecomputing.com/odbc/Snowkey-3C98F63C9292CE02-gpg /tmp/snowflake-gpg-3C98F63C9292CE02.asc
RUN mkdir -p ~/.gnupg \
    && chmod 700 ~/.gnupg \
    && echo "disable-ipv6" >> ~/.gnupg/dirmngr.conf \
    && mkdir -p /etc/gnupg \
    && echo "allow-weak-digest-algos" >> /etc/gnupg/gpg.conf \
    && mkdir -p /usr/share/debsig/keyrings/$SNOWFLAKE_ODBC_GPG_FINGERPRINT \
    && { gpg --import /tmp/snowflake-gpg-3C98F63C9292CE02.asc \
        || gpg --keyserver hkp://keyserver.ubuntu.com --keyserver-options timeout=30 --recv-keys $SNOWFLAKE_ODBC_GPG_FINGERPRINT; } \
    && { gpg --import /tmp/snowflake-gpg-2A3149C82551A34A.asc \
        || gpg --keyserver hkp://keyserver.ubuntu.com --keyserver-options timeout=30 --recv-keys $SNOWFLAKE_SNOWSQL_GPG_KEY_ID; } \
    && gpg --export $SNOWFLAKE_ODBC_GPG_FINGERPRINT > /usr/share/debsig/keyrings/$SNOWFLAKE_ODBC_GPG_FINGERPRINT/debsig.gpg \
    && echo "$SNOWFLAKE_ODBC_SHA256  /tmp/snowflake-odbc.deb" | sha256sum -c - \
    && debsig-verify /tmp/snowflake-odbc.deb \
    && gpg --verify /tmp/snowsql-linux_x86_64.bash.sig /usr/bin/snowsql-linux_x86_64.bash \
    && gpg --batch --delete-key --yes $SNOWFLAKE_ODBC_GPG_FINGERPRINT \
    && gpg --batch --delete-key --yes $SNOWFLAKE_SNOWSQL_GPG_KEY_ID \
    && dpkg -i /tmp/snowflake-odbc.deb \
    && test -f "$SNOWFLAKE_ODBC_DRIVER_LIB" \
    && { ! ldd "$SNOWFLAKE_ODBC_DRIVER_LIB" | grep 'not found'; } \
    && SNOWSQL_DEST=/usr/bin SNOWSQL_LOGIN_SHELL=~/.profile bash /usr/bin/snowsql-linux_x86_64.bash \
    && rm /tmp/snowflake-odbc.deb

RUN cat <<EOF > /etc/odbcinst.ini
[ODBC Drivers]
SnowflakeDSIIDriver=Installed

[SnowflakeDSIIDriver]
APILevel=1
ConnectFunctions=YYY
Description=Snowflake DSII
Driver=${SNOWFLAKE_ODBC_DRIVER_LIB}
DriverODBCVer=03.80
SQLLevel=1
EOF

## Composer - deps always cached unless changed
# First copy only composer files
COPY composer.* /code/

# Download dependencies, but don't run scripts or init autoloaders as the app is missing
RUN composer install $COMPOSER_FLAGS --no-scripts --no-autoloader

# Copy rest of the app
COPY . /code/

# Run normal composer - all deps are cached already
RUN composer install $COMPOSER_FLAGS

CMD ["php", "/code/src/run.php"]
