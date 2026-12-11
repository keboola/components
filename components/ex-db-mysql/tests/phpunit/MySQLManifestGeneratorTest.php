<?php

declare(strict_types=1);

namespace Keboola\DbExtractor\Tests;

use Keboola\DbExtractor\Adapter\ValueObject\ExportResult;
use Keboola\DbExtractor\Adapter\ValueObject\QueryMetadata;
use Keboola\DbExtractor\Extractor\MySQLDbConnectionFactory;
use Keboola\DbExtractor\Extractor\MySQLManifestGenerator;
use Keboola\DbExtractor\Extractor\MySQLMetadataProvider;
use Keboola\DbExtractor\FunctionalTests\PdoTestConnection;
use Keboola\DbExtractor\TableResultFormat\Metadata\Manifest\DefaultManifestSerializer;
use Keboola\DbExtractor\TraitTests\RemoveAllTablesTrait;
use Keboola\DbExtractor\TraitTests\Tables\InvisibleColumnTableTrait;
use Keboola\DbExtractorConfig\Configuration\ValueObject\ExportConfig;
use PDO;
use PHPUnit\Framework\TestCase;
use Psr\Log\NullLogger;

class MySQLManifestGeneratorTest extends TestCase
{
    use InvisibleColumnTableTrait;
    use RemoveAllTablesTrait;

    protected PDO $connection;

    protected function setUp(): void
    {
        parent::setUp();
        $this->connection = PdoTestConnection::createConnection();
        $version = $this->connection->getAttribute(PDO::ATTR_SERVER_VERSION);
        if (!is_string($version) || version_compare($version, '8.0.23', '<')) {
            $this->fail(sprintf(
                'INVISIBLE columns need MySQL 8.0.23+, the test database is %s.',
                var_export($version, true),
            ));
        }
        $this->removeAllTables();
        $this->createInvisibleColumnTable();
    }

    /**
     * Both exports of the same table share one generator, as the rows of a legacy configuration do.
     */
    public function testManifestListsInvisibleColumnsOnlyWhenSelected(): void
    {
        $generator = $this->createGenerator();

        $this->assertSame(['id', 'email'], $this->getManifestColumns($generator, []));
        $this->assertSame(
            ['id', 'email', 'serviceEmail'],
            $this->getManifestColumns($generator, ['id', 'email', 'serviceEmail']),
        );
        $this->assertSame(['id', 'email'], $this->getManifestColumns($generator, []));
    }

    private function createGenerator(): MySQLManifestGenerator
    {
        $createProvider = fn(bool $skipInvisibleColumns) => new MySQLMetadataProvider(
            MySQLDbConnectionFactory::create(PdoTestConnection::createDbConfig(), new NullLogger(), 1),
            (string) getenv('MYSQL_DB_DATABASE'),
            true,
            $skipInvisibleColumns,
        );

        return new MySQLManifestGenerator(
            $createProvider(false),
            new DefaultManifestSerializer(),
            'MySQL',
            $createProvider(true),
        );
    }

    /**
     * @param string[] $columns
     * @return string[]
     */
    private function getManifestColumns(MySQLManifestGenerator $generator, array $columns): array
    {
        $exportConfig = ExportConfig::fromArray([
            'table' => ['schema' => (string) getenv('MYSQL_DB_DATABASE'), 'tableName' => 'invisible_column'],
            'columns' => $columns,
            'outputTable' => 'in.c-main.invisible-column',
            'primaryKey' => [],
            'retries' => 1,
        ]);
        $exportResult = new ExportResult('/tmp/out.csv', 2, $this->createMock(QueryMetadata::class), false, null);

        $manifest = $generator->generate($exportConfig, $exportResult);

        return array_column($manifest['schema'], 'name');
    }
}
