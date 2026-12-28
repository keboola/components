<?php

declare(strict_types=1);

namespace Keboola\TelemetryData\Tests;

use Keboola\TelemetryData\SnowflakeUnderscoreDriver;
use PHPUnit\Framework\TestCase;

class SnowflakeUnderscoreDriverTest extends TestCase
{
    public function testDsnPreservesUnderscoresInHostname(): void
    {
        $dsn = SnowflakeUnderscoreDriver::buildDsn([
            'host' => 'my_account.snowflakecomputing.com',
            'user' => 'user',
            'password' => 'pass',
            'warehouse' => 'WH',
            'database' => 'DB',
        ]);

        self::assertStringStartsWith('Driver=SnowflakeDSIIDriver;Server=my_account.snowflakecomputing.com', $dsn);
        self::assertStringEndsWith(';preserve_underscores_in_hostname=true', $dsn);
    }
}
