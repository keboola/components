<?php

declare(strict_types=1);

require __DIR__ . '/../../vendor/autoload.php';

// Import datasets by NodeJs script. Replay through the recording proxy is offline: the cassettes hold the data.
if (getenv('VCR_CONTROL_URL') !== false && getenv('VCR_MODE') !== 'record') {
    return;
}
passthru(sprintf('nodejs %s/fixtures/import/importDatasets.js', __DIR__), $exitCode);
if ($exitCode !== 0) {
    exit($exitCode);
}
