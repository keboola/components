FROM keboola/db-component-ssh-proxy:latest AS sshproxy
FROM php:7.4-cli
# Debian 11 (bullseye) is end of life: its packages moved to archive.debian.org.
RUN sed -i -e 's|http://deb.debian.org|http://archive.debian.org|g' -e 's|http://security.debian.org|http://archive.debian.org|g' /etc/apt/sources.list

ARG DEBIAN_FRONTEND=noninteractive
ARG COMPOSER_FLAGS="--prefer-dist --no-interaction"
ENV COMPOSER_ALLOW_SUPERUSER=1
ENV COMPOSER_PROCESS_TIMEOUT 3600

RUN apt-get update && apt-get install -y \
        git \
        unzip \
        ssh \
        firebird-dev \
   --no-install-recommends && rm -r /var/lib/apt/lists/*

RUN docker-php-ext-install pdo_firebird && \
    docker-php-ext-enable pdo_firebird

# Composer 2.11 loads another class than older versions where two libraries declare the same one (UserException), and
# a wrong configuration then crashes the job instead of reporting its error.
RUN curl -sS https://getcomposer.org/installer | php -- --version=2.2.25 --install-dir=/usr/local/bin/ --filename=composer

ADD . /code
WORKDIR /code
RUN echo "memory_limit = -1" >> /etc/php.ini
RUN composer install --no-interaction

COPY --from=sshproxy /root/.ssh /root/.ssh

CMD php ./run.php --data=/data
