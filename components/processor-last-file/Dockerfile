# Composer runs in its own stage: apt rejects the archive of the old Debian in the PHP image below (expired signing
# keys).
FROM composer:1.6.5 AS vendor
COPY . /code
WORKDIR /code
RUN composer install --no-interaction

# the PHP version of the released image
FROM php:7.2.6-cli
COPY ./php/php.ini /usr/local/etc/php/php.ini
COPY . /code
COPY --from=vendor /code/vendor /code/vendor

WORKDIR /code

ENTRYPOINT php /code/src/main.php --data=/data
