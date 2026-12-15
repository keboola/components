<?php

declare(strict_types=1);

namespace Keboola\DbExtractor\Tests;

use Keboola\DbExtractor\Extractor\CopyAdapterQueryMetadata;
use Keboola\DbExtractor\Extractor\PgSQLConnectionFactory;
use Keboola\DbExtractor\TraitTests\DbConfigTrait;
use PHPUnit\Framework\Assert;
use PHPUnit\Framework\TestCase;
use Psr\Log\NullLogger;

class CopyAdapterQueryMetadataTest extends TestCase
{
    use DbConfigTrait;

    public function testColumnsAfterServerDroppedConnection(): void
    {
        $factory = new PgSQLConnectionFactory(new NullLogger());
        $connection = $factory->create($this->createDbConfig());
        $pid = $connection->query('SELECT pg_backend_pid() AS pid')->fetchAll()[0]['pid'];
        $killer = $factory->create($this->createDbConfig());
        $killer->query(sprintf('SELECT pg_terminate_backend(%s)', var_export($pid, true)));

        $metadata = new CopyAdapterQueryMetadata($connection, 'SELECT 1 AS id, \'a\' AS name;');

        Assert::assertSame(['id', 'name'], $metadata->getColumns()->getNames());
    }
}
