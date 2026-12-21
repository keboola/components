FROM php:7.0

# Debian 9 is end of life and apt rejects its archive (expired signing keys). These are the packages of the released
# image 1.0.0, checked by their checksums: openssh-client holds the ssh-keygen the component runs, Composer needs unzip.
RUN cd /tmp \
 && curl -fsSLO http://archive.debian.org/debian/pool/main/o/openssh/openssh-client_7.4p1-10+deb9u7_amd64.deb \
 && curl -fsSLO http://archive.debian.org/debian/pool/main/u/unzip/unzip_6.0-21+deb9u2_amd64.deb \
 && echo "31d4b1316e01416b20f202ca7d3208edc2e530b28fa229fe15707fafa6d100a7  openssh-client_7.4p1-10+deb9u7_amd64.deb" | sha256sum -c \
 && echo "f9c08a03f901d6f008f40b81e13c5f46c3d3f353ed9dea93247aad7a431bb176  unzip_6.0-21+deb9u2_amd64.deb" | sha256sum -c \
 && dpkg -i openssh-client_*.deb unzip_*.deb \
 && rm *.deb

COPY --from=composer:2.2.18 /usr/bin/composer /usr/local/bin/composer

ADD . /code
WORKDIR /code

RUN echo "memory_limit = -1" >> /etc/php.ini
RUN composer install --no-interaction


CMD php ./src/run.php --data=/data