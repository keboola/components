FROM php:7.2-cli

WORKDIR /code

# Debian 10/11 (buster/bullseye) reached end of life, so their packages moved from deb.debian.org to
# archive.debian.org. Without this the image does not build ("404 Not Found" on apt-get). Same packages, frozen.
RUN sed -i \
        -e 's|http://deb.debian.org/debian-security|http://archive.debian.org/debian-security|g' \
        -e 's|http://security.debian.org/debian-security|http://archive.debian.org/debian-security|g' \
        -e 's|http://deb.debian.org/debian|http://archive.debian.org/debian|g' \
        /etc/apt/sources.list \
    && echo 'Acquire::Check-Valid-Until "false";' > /etc/apt/apt.conf.d/99no-check-valid-until

RUN apt-get update && apt-get install -y \
        git \
        unzip \
   --no-install-recommends && rm -r /var/lib/apt/lists/*

# mailparse 3.1.4 and newer need PHP 7.3; 3.1.3 is the last release for PHP 7.2.
RUN pecl install mailparse-3.1.3

# The lock file needs Composer 1 (ocramius/package-versions 1.3.0 requires composer-plugin-api ^1.0).
RUN curl -sS https://getcomposer.org/installer | php -- --1 \
  && mv /code/composer.phar /usr/local/bin/composer

COPY . /code/
COPY ./docker/php/php.ini /usr/local/etc/php/php.ini
WORKDIR /code

RUN composer install

CMD php ./src/run.php run /data
