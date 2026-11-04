FROM php:7.4

# setup the python environment
WORKDIR /tmp

# Debian 10/11 (buster/bullseye) reached end of life, so their packages moved from deb.debian.org to
# archive.debian.org. Without this the image does not build ("404 Not Found" on apt-get). Same packages, frozen.
RUN sed -i \
        -e 's|http://deb.debian.org/debian-security|http://archive.debian.org/debian-security|g' \
        -e 's|http://security.debian.org/debian-security|http://archive.debian.org/debian-security|g' \
        -e 's|http://deb.debian.org/debian|http://archive.debian.org/debian|g' \
        /etc/apt/sources.list \
    && echo 'Acquire::Check-Valid-Until "false";' > /etc/apt/apt.conf.d/99no-check-valid-until

RUN apt-get update && apt-get install -y wget git tar python unzip
RUN wget https://bootstrap.pypa.io/pip/2.7/get-pip.py
RUN python get-pip.py
RUN pip install PyYaml
RUN pip install -U pytest
RUN pip install httplib2

# install php composer
RUN cd \
  && curl -sS https://getcomposer.org/installer | php \
  && ln -s /root/composer.phar /usr/local/bin/composer

# add source code and libs
ADD . /home

# setup tde libs
WORKDIR /home/libs
RUN tar xvzf TDE-API-Python-Linux-64Bit.gz
WORKDIR DataExtract-8300.15.0308.1149
RUN python setup.py build
RUN python setup.py install

#setup php app
WORKDIR /home/php
RUN composer install --no-interaction

WORKDIR /home
RUN du -sh *
CMD ./src/run.sh
