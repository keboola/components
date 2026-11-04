FROM php:7.3
MAINTAINER Jakub Matejka <jakub@keboola.com>

ENV DEBIAN_FRONTEND noninteractive

# Debian 10/11 (buster/bullseye) reached end of life, so their packages moved from deb.debian.org to
# archive.debian.org. Without this the image does not build ("404 Not Found" on apt-get). Same packages, frozen.
RUN sed -i \
        -e 's|http://deb.debian.org/debian-security|http://archive.debian.org/debian-security|g' \
        -e 's|http://security.debian.org/debian-security|http://archive.debian.org/debian-security|g' \
        -e 's|http://deb.debian.org/debian|http://archive.debian.org/debian|g' \
        /etc/apt/sources.list \
    && echo 'Acquire::Check-Valid-Until "false";' > /etc/apt/apt.conf.d/99no-check-valid-until

RUN apt-get update && apt-get install unzip git -y
RUN cd && curl -sS https://getcomposer.org/installer | php && ln -s /root/composer.phar /usr/local/bin/composer
# Xdebug 3.2 and newer need PHP 8.0; 3.1.6 is the last release for PHP 7.3.
RUN pecl install xdebug-3.1.6 && docker-php-ext-enable xdebug

ADD . /code

RUN cd /code && composer install --prefer-dist --no-interaction

WORKDIR /code

CMD php ./src/run.php --data=/data
