FROM php:7-cli
# Debian 11 (bullseye) is end of life: its packages moved to archive.debian.org.
RUN sed -i -e 's|http://deb.debian.org|http://archive.debian.org|g' -e 's|http://security.debian.org|http://archive.debian.org|g' /etc/apt/sources.list

ENV DEBIAN_FRONTEND noninteractive
ENV COMPOSER_ALLOW_SUPERUSER 1

WORKDIR /tmp/

# The lock file needs Composer 1 (ocramius/package-versions requires composer-plugin-api ^1.0).
RUN apt-get update && apt-get install -y --no-install-recommends \
	    git \
        libzip-dev \
        zlib1g-dev \
	&& rm -r /var/lib/apt/lists/* \
	&& docker-php-ext-install -j$(nproc) zip \
	&& curl -sS --fail https://getcomposer.org/installer | php -- --1 \
	&& mv /tmp/composer.phar /usr/local/bin/composer 

COPY . /code/
WORKDIR /code/
RUN composer install --no-interaction
CMD ["php", "/code/main.php"]
