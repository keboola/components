#!/bin/sh
# Unit tests once per Storage stack (AWS and Azure, like the old CI matrix); each stack has its own cassettes in
# tests/phpunit/cassettes/<stack host>/. The datadir tests make no HTTP call, so they run once.
set -eu
KBC_TEST_URL=https://connection.keboola.com/ KBC_TEST_TOKEN="$KBC_TEST_TOKEN_AWS" composer tests-phpunit
KBC_TEST_URL=https://connection.north-europe.azure.keboola.com/ KBC_TEST_TOKEN="$KBC_TEST_TOKEN_AZURE" \
    composer tests-phpunit
composer tests-datadir
