FROM php:7
# Debian 11 (bullseye) is end of life: its packages moved to archive.debian.org.
RUN sed -i -e 's|http://deb.debian.org|http://archive.debian.org|g' -e 's|http://security.debian.org|http://archive.debian.org|g' /etc/apt/sources.list

RUN apt-get update && apt-get install -y \
        git \
        unzip \
   --no-install-recommends && rm -r /var/lib/apt/lists/*

COPY ./php/php.ini /usr/local/etc/php/php.ini
COPY . /code

WORKDIR /code

RUN curl -sS https://getcomposer.org/installer | php \
  && mv ./composer.phar /usr/local/bin/composer

RUN composer install --no-interaction

ENTRYPOINT php /code/src/main.php --data=/data
