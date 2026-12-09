# PHP of the released image 1.2.0 (built 2023-03-10 from php:8-cli). Its Debian 11 (bullseye) is end of life: its
# packages moved to archive.debian.org.
FROM php:8.2.3-cli
RUN sed -i -e 's|http://deb.debian.org|http://archive.debian.org|g' -e 's|http://security.debian.org|http://archive.debian.org|g' /etc/apt/sources.list

ARG DEBIAN_FRONTEND=noninteractive
ENV COMPOSER_ALLOW_SUPERUSER 1

WORKDIR /tmp/

RUN apt-get update && apt-get install -y --no-install-recommends \
        libzip-dev \
        unzip \
	&& rm -r /var/lib/apt/lists/* \
	&& docker-php-ext-install zip \
	&& curl -sS https://getcomposer.org/installer | php -- --install-dir=/usr/local/bin/ --filename=composer

COPY . /code/
WORKDIR /code/
RUN composer install --no-interaction
CMD ["php", "/code/src/run.php"]
