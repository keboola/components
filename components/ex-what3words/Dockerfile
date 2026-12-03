# Composer runs in its own stage: the PHP image below has no unzip, and apt rejects the archive of its old Debian
# (expired signing keys).
FROM composer:1.5.2 AS vendor
COPY . /code/
WORKDIR /code/
RUN composer install --no-interaction

# the PHP version of the released image
FROM php:7.1.11-cli
COPY . /code/
COPY --from=vendor /code/vendor /code/vendor
WORKDIR /code/
CMD ["php", "/code/main.php"]
