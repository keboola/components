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
# Composer ran with the PHP of its own image: fail the build when this PHP misses an extension that a library needs.
RUN --mount=type=bind,from=composer:1.10,source=/usr/bin/composer,target=/usr/bin/composer composer check-platform-reqs
CMD ["php", "/code/main.php"]
