<?php

declare(strict_types=1);

namespace Keboola\DbExtractor\Tests;

use Keboola\DbExtractor\Extractor\Snowflake;
use Keboola\DbExtractor\Extractor\SnowflakeMetadataProvider;
use Keboola\DbExtractor\Extractor\SnowflakeOdbcConnection;
use Keboola\DbExtractor\Extractor\SnowflakeQueryFactory;
use Keboola\DbExtractor\TableResultFormat\Metadata\Builder\ColumnBuilder;
use Keboola\DbExtractor\TableResultFormat\Metadata\ValueObject\Column;
use Keboola\DbExtractor\TableResultFormat\Metadata\ValueObject\ColumnCollection;
use Keboola\DbExtractor\TraitTests\QuoteIdentifierTrait;
use Keboola\DbExtractor\TraitTests\QuoteTrait;
use Keboola\DbExtractorConfig\Configuration\ValueObject\ExportConfig;
use PHPUnit\Framework\TestCase;

class SnowflakeQueryFactoryTest extends TestCase
{
    use QuoteTrait;
    use QuoteIdentifierTrait;

    /**
     * @dataProvider incrementalWhereDataProvider
     */
    public function testIncrementalWhereClause(
        string $colType,
        string $lastFetchedRow,
        string $expectedWhere,
        ?int $limit = null,
    ): void {
        $params = [
            'outputTable' => 'test',
            'query' => '',
            'primaryKey' => [],
            'retries' => 1,
            'table' => [
                'tableName' => 'events',
                'schema' => 'mySchema',
            ],
            'columns' => ['id', 'event_ts'],
            'incrementalFetchingColumn' => 'event_ts',
            'incrementalFetchingLimit' => $limit,
        ];
        $exportConfig = ExportConfig::fromArray($params);

        $metadataProvider = $this->createMock(SnowflakeMetadataProvider::class);
        $columns = array_map(static function (array $data): Column {
            $builder = ColumnBuilder::create();
            $builder->setName($data['name']);
            $builder->setType($data['type']);
            return $builder->build();
        }, [
            ['name' => 'id', 'type' => 'INTEGER'],
            ['name' => 'event_ts', 'type' => 'TIMESTAMP_LTZ'],
        ]);
        $metadataProvider->method('getColumnsInfo')->willReturn(new ColumnCollection($columns));

        $connection = $this->createMock(SnowflakeOdbcConnection::class);
        $connection->method('quote')->willReturnCallback(fn (string $str): string => $this->quote($str));
        $connection->method('quoteIdentifier')->willReturnCallback(
            fn (string $str): string => $this->quoteIdentifier($str),
        );

        $queryFactory = new SnowflakeQueryFactory($metadataProvider, ['lastFetchedRow' => $lastFetchedRow]);
        $queryFactory->setIncrementalFetchingColType($colType);

        $expectedSql = sprintf(
            'SELECT "id", "event_ts" FROM "mySchema"."events" %s ORDER BY "event_ts"%s',
            $expectedWhere,
            $limit !== null ? ' LIMIT ' . $limit : '',
        );

        $this->assertSame($expectedSql, $queryFactory->create($exportConfig, $connection));
        $this->assertSame(
            $expectedWhere . ' ORDER BY "event_ts"',
            $queryFactory->createIncrementalAddon($exportConfig, $connection),
        );
    }

    public function incrementalWhereDataProvider(): array
    {
        return [
            'timestamp_tz canonical UTC with FF9' => [
                Snowflake::INCREMENT_TYPE_TIMESTAMP_TZ,
                '2026-12-10 11:00:59.134567890 +00:00',
                'WHERE "event_ts" >= TO_TIMESTAMP_TZ('
                . "'2026-12-10 11:00:59.134567890 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM')",
            ],
            'timestamp_tz canonical with non-UTC offset' => [
                Snowflake::INCREMENT_TYPE_TIMESTAMP_TZ,
                '2026-12-10 12:00:59.134 +01:00',
                'WHERE "event_ts" >= TO_TIMESTAMP_TZ('
                . "'2026-12-10 12:00:59.134 +01:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM')",
            ],
            'timestamp_tz offset without fractional seconds' => [
                Snowflake::INCREMENT_TYPE_TIMESTAMP_TZ,
                '2026-12-10 11:00:59 +00:00',
                "WHERE \"event_ts\" >= TO_TIMESTAMP_TZ('2026-12-10 11:00:59 +00:00', 'YYYY-MM-DD HH24:MI:SS TZH:TZM')",
            ],
            'timestamp_tz ISO-8601 Z format' => [
                Snowflake::INCREMENT_TYPE_TIMESTAMP_TZ,
                '2026-12-10T11:00:59.134567890Z',
                "WHERE \"event_ts\" >= TO_TIMESTAMP_TZ('2026-12-10T11:00:59.134567890Z')",
            ],
            'timestamp_tz compact offset format' => [
                Snowflake::INCREMENT_TYPE_TIMESTAMP_TZ,
                '2026-12-10 12:00:59.134 +0100',
                "WHERE \"event_ts\" >= TO_TIMESTAMP_TZ('2026-12-10 12:00:59.134 +0100')",
            ],
            'timestamp_tz legacy offset-less with microseconds' => [
                Snowflake::INCREMENT_TYPE_TIMESTAMP_TZ,
                '2026-12-10 11:00:59.134000',
                'WHERE "event_ts" >= TO_TIMESTAMP_TZ('
                . "'2026-12-10 11:00:59.134000 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM')",
            ],
            'timestamp_tz legacy offset-less without fractional seconds' => [
                Snowflake::INCREMENT_TYPE_TIMESTAMP_TZ,
                '2026-12-10 11:00:59',
                "WHERE \"event_ts\" >= TO_TIMESTAMP_TZ('2026-12-10 11:00:59 +00:00', 'YYYY-MM-DD HH24:MI:SS TZH:TZM')",
            ],
            'timestamp_tz with limit' => [
                Snowflake::INCREMENT_TYPE_TIMESTAMP_TZ,
                '2026-12-10 11:00:59.134567890 +00:00',
                'WHERE "event_ts" >= TO_TIMESTAMP_TZ('
                . "'2026-12-10 11:00:59.134567890 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM')",
                100,
            ],
            'timestamp_ntz unchanged quoted literal' => [
                Snowflake::INCREMENT_TYPE_TIMESTAMP,
                '2026-12-10 11:00:59.134000',
                "WHERE \"event_ts\" >= '2026-12-10 11:00:59.134000'",
            ],
            'date unchanged quoted literal' => [
                Snowflake::INCREMENT_TYPE_DATE,
                '2026-12-10',
                "WHERE \"event_ts\" >= '2026-12-10'",
            ],
            'numeric unchanged unquoted literal' => [
                Snowflake::INCREMENT_TYPE_NUMERIC,
                '42',
                'WHERE "event_ts" >= 42',
            ],
        ];
    }
}
