<?php

require __DIR__ . '/../vendor/autoload.php';

$dotenv = Dotenv\Dotenv::createMutable(__DIR__ . '/../');
$dotenv->safeLoad();

// Replay (recording proxy, offline) answers every request from the cassettes: placeholders are enough. The token
// is far from expiry, so the replayed test never asks for a new one.
if (\Keboola\VcrTests\VcrControlClient::isReplay()) {
    $placeholders = [
        'ENV_GMAIL_EXTRACTOR_APP_KEY' => 'dummy-app-key',
        'ENV_GMAIL_EXTRACTOR_APP_SECRET' => 'dummy-app-secret',
        'ENV_GMAIL_EXTRACTOR_ACCESS_TOKEN_JSON' => json_encode([
            'access_token' => 'dummy-access-token',
            'token_type' => 'Bearer',
            'expires_in' => 3600,
            'refresh_token' => 'dummy-refresh-token',
            'created' => 4102444800,
        ]),
    ];
    foreach ($placeholders as $name => $value) {
        if (empty(getenv($name))) {
            putenv($name . '=' . $value);
        }
    }
}

$environments = [
    'ENV_GMAIL_EXTRACTOR_APP_KEY',
    'ENV_GMAIL_EXTRACTOR_APP_SECRET',
    'ENV_GMAIL_EXTRACTOR_ACCESS_TOKEN_JSON',
];

foreach ($environments as $environment) {
    if (empty(getenv($environment))) {
        throw new RuntimeException(sprintf('Missing environment "%s".', $environment));
    }
}

// Base class of the tests that read the seed emails of tests/vcr-seed.md (outside the test suite directory, so load it here)
require __DIR__ . '/MailboxTestCase.php';
