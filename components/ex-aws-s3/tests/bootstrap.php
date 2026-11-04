<?php

use Keboola\VcrTests\VcrControlClient;
use Symfony\Component\Process\Process;

require __DIR__ . '/../vendor/autoload.php';
define('ROOT_PATH', __DIR__ . '/..');

// Offline replay: the cassettes hold the bucket content the fixtures had when they were recorded.
if (!VcrControlClient::isReplay()) {
    $process = Process::fromShellCommandline(sprintf('php %s/loadS3.php', __DIR__));
    $process
        ->setTimeout(2000)
        ->mustRun();
}
