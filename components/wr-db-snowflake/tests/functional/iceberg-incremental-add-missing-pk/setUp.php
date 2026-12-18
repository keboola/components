<?php

declare(strict_types=1);

use Keboola\DbWriter\Snowflake\FunctionalTests\DatadirTest;

return function (DatadirTest $test): void {
    $test->connection->exec('CREATE ICEBERG TABLE "simple" (
        "id" INT,
        "name" VARCHAR,
        "glasses" VARCHAR
    ) CATALOG = \'SNOWFLAKE\'');
    $test->connection->exec('INSERT INTO "simple" VALUES (0, \'Replaced by incremental load\', \'no\')');
    $test->connection->exec('INSERT INTO "simple" VALUES (99, \'Kept by incremental load\', \'yes\')');
};
