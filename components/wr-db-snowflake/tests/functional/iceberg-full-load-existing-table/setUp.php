<?php

declare(strict_types=1);

use Keboola\DbWriter\Snowflake\FunctionalTests\DatadirTest;

return function (DatadirTest $test): void {
    $test->connection->exec('CREATE ICEBERG TABLE "simple" (
        "id" INT,
        "name" VARCHAR,
        "glasses" VARCHAR,
        PRIMARY KEY ("id")
    ) CATALOG = \'SNOWFLAKE\'');
    $test->connection->exec('INSERT INTO "simple" VALUES (99, \'Removed by full load\', \'no\')');
};
