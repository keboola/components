<?php

declare(strict_types=1);

require __DIR__ . '/../vendor/autoload.php';

use Keboola\OneDriveExtractor\Fixtures\FixturesCatalog;
use Keboola\OneDriveExtractor\Fixtures\FixturesUtils;
use Keboola\VcrTests\VcrControlClient;

if (VcrControlClient::isReplay()) {
    // Offline replay: the fixture ids the cassettes were recorded with, no OneDrive upload.
    FixturesCatalog::initializeFromSnapshot();
} else {
    FixturesCatalog::initialize();
    if (VcrControlClient::mode() === 'record') {
        FixturesCatalog::load()->storeSnapshot();
    }
}
FixturesUtils::disableLog();
