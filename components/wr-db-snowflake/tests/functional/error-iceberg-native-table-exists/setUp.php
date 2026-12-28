<?php

declare(strict_types=1);

use Keboola\DbWriter\Snowflake\FunctionalTests\DatadirTest;

return function (DatadirTest $test): void {
    $test->connection->exec('CREATE TABLE "simple" ("id" INT, "name" VARCHAR(255), "glasses" VARCHAR(255))');
};
