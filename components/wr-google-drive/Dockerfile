FROM php:7.4-cli
MAINTAINER Miro Cillik <miro@keboola.com>

ENV COMPOSER_PROCESS_TIMEOUT=600

# Deps
# Debian 11 (bullseye) reached end of life, so its packages were moved off
# deb.debian.org to archive.debian.org. Without this the image stopped building
# with "404 Not Found" on every package.
RUN sed -i \
        -e 's|http://deb.debian.org/debian-security|http://archive.debian.org/debian-security|g' \
        -e 's|http://security.debian.org/debian-security|http://archive.debian.org/debian-security|g' \
        -e 's|http://deb.debian.org/debian|http://archive.debian.org/debian|g' \
        /etc/apt/sources.list \
    && echo 'Acquire::Check-Valid-Until "false";' > /etc/apt/apt.conf.d/99no-check-valid-until

RUN apt-get update
RUN apt-get install -y wget curl make git bzip2 time libzip-dev zip unzip libssl-dev openssl vim

# PHP
RUN docker-php-ext-install sockets

# Composer
WORKDIR /root
RUN cd \
  && curl -sS https://getcomposer.org/installer | php \
  && ln -s /root/composer.phar /usr/local/bin/composer

# Main
ADD . /code
WORKDIR /code
RUN echo "memory_limit = -1" >> /usr/local/etc/php/php.ini
RUN echo "date.timezone = \"Europe/Prague\"" >> /usr/local/etc/php/php.ini
RUN composer selfupdate && composer install --no-interaction

CMD php ./run.php --data=/data
