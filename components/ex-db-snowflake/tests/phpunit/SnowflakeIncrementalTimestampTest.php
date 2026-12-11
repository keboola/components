<?php

declare(strict_types=1);

namespace Keboola\DbExtractor\Tests;

use Keboola\Component\JsonHelper;
use Keboola\DbExtractor\Configuration\ValueObject\SnowflakeDatabaseConfig;
use Keboola\DbExtractor\Extractor\SnowflakeConnectionFactory;
use Keboola\DbExtractor\Extractor\SnowflakeMetadataProvider;
use Keboola\DbExtractor\Extractor\SnowflakeQueryFactory;
use Keboola\DbExtractor\Extractor\SnowsqlExportAdapter;
use Keboola\DbExtractor\FunctionalTests\TestConnection;
use Keboola\DbExtractor\SnowflakeApplication;
use Keboola\DbExtractor\Tests\Traits\ConfigTrait;
use Keboola\DbExtractor\TraitTests\RemoveAllTablesTrait;
use Keboola\DbExtractorConfig\Configuration\ValueObject\ExportConfig;
use Keboola\SnowflakeDbAdapter\Connection;
use Keboola\SnowflakeDbAdapter\QueryBuilder;
use Keboola\Temp\Temp;
use PHPUnit\Framework\TestCase;
use Psr\Log\NullLogger;
use Psr\Log\Test\TestLogger;
use Symfony\Component\Filesystem\Filesystem;

class SnowflakeIncrementalTimestampTest extends TestCase
{
    use ConfigTrait;
    use RemoveAllTablesTrait;

    protected Connection $connection;

    private Temp $temp;

    private ?string $originalUserTimezone = null;

    protected function setUp(): void
    {
        parent::setUp();
        $this->temp = new Temp('ex-snowflake-inc-tz');
        $this->connection = TestConnection::createConnection();
        $this->removeAllTables();
        $this->originalUserTimezone = $this->getUserTimezone((string) getenv('SNOWFLAKE_DB_USER'));
    }

    protected function tearDown(): void
    {
        $this->restoreUserTimezone((string) getenv('SNOWFLAKE_DB_USER'), $this->originalUserTimezone);
        parent::tearDown();
    }

    /**
     * Step 1 diagnostic: records raw odbc_fetch_array MAX(col), SnowSQL unload output,
     * and raw WHERE col >= '<driver_value>' behavior across session timezones and column types.
     */
    public function testStep1DriverAndUnloadBehaviorDiagnostic(): void
    {
        $this->connection->query('CREATE OR REPLACE TABLE "step1_tz_diag" (
            "id" INT,
            "col_ltz" TIMESTAMP_LTZ(9),
            "col_ntz" TIMESTAMP_NTZ(9),
            "col_tz" TIMESTAMP_TZ(9)
        )');

        $this->connection->query(
            'INSERT INTO "step1_tz_diag" VALUES ' .
            "(1, TO_TIMESTAMP_LTZ('2026-12-10 09:30:00.123456789 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM'), " .
            "'2026-12-10 09:30:00.123456789', " .
            "TO_TIMESTAMP_TZ('2026-12-10 09:30:00.123456789 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM')), " .
            "(2, TO_TIMESTAMP_LTZ('2026-12-10 10:15:00.500000000 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM'), " .
            "'2026-12-10 10:15:00.500000000', " .
            "TO_TIMESTAMP_TZ('2026-12-10 10:15:00.500000000 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM')), " .
            "(3, TO_TIMESTAMP_LTZ('2026-12-10 11:00:59.134567890 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM'), " .
            "'2026-12-10 11:00:59.134567890', " .
            "TO_TIMESTAMP_TZ('2026-12-10 13:00:59.134567890 +02:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM'))",
        );

        $dbArr = TestConnection::getDbConfigArray();
        $dbArr['#privateKey'] = $dbArr['privateKey'];
        unset($dbArr['privateKey'], $dbArr['password']);
        $dbConfig = SnowflakeDatabaseConfig::fromArray($dbArr);

        $factory = new SnowflakeConnectionFactory(new NullLogger(), 1);
        $odbcConn = $factory->create($dbConfig);
        $metadataProvider = new SnowflakeMetadataProvider($odbcConn, $dbConfig);
        $queryFactory = new SnowflakeQueryFactory($metadataProvider, []);
        $adapter = new SnowsqlExportAdapter(new NullLogger(), $odbcConn, $queryFactory, $metadataProvider, $dbConfig);

        $timezones = ['Europe/Bratislava', 'America/Los_Angeles', 'UTC'];
        $cols = ['col_ltz', 'col_ntz', 'col_tz'];
        $maxVals = [];
        $unloadVals = [];

        foreach ($timezones as $tz) {
            $odbcConn->query(sprintf("ALTER SESSION SET TIMEZONE = '%s'", $tz));
            $outDir = $this->temp->getTmpFolder() . '/diag_' . preg_replace('/[^a-zA-Z0-9]/', '_', $tz);
            @mkdir($outDir, 0777, true);
            $exportConfig = ExportConfig::fromArray([
                'outputTable' => 'diag_' . strtolower((string) preg_replace('/[^a-zA-Z0-9]/', '_', $tz)),
                'table' => [
                    'tableName' => 'step1_tz_diag',
                    'schema' => (string) getenv('SNOWFLAKE_DB_SCHEMA'),
                ],
                'columns' => ['id', 'col_ltz', 'col_ntz', 'col_tz'],
                'primaryKey' => [],
                'retries' => 1,
            ]);
            $adapter->export($exportConfig, $outDir);
            $csv = $this->readExportedCsv($outDir);
            foreach (explode("\n", trim($csv)) as $line) {
                $fields = str_getcsv($line);
                if (($fields[0] ?? '') === '3') {
                    $unloadVals[$tz] = [
                        'col_ltz' => $fields[1] ?? '',
                        'col_ntz' => $fields[2] ?? '',
                        'col_tz' => $fields[3] ?? '',
                    ];
                }
            }
            foreach ($cols as $col) {
                $res = $odbcConn->query(sprintf('SELECT MAX("%s") AS "%s" FROM "step1_tz_diag"', $col, $col))
                    ->fetchAll();
                $rawVal = $res[0][$col] ?? '';
                $maxVals[$tz][$col] = is_scalar($rawVal) ? (string) $rawVal : '';
            }
        }

        // Insert rows 4 (11:30 UTC) and 5 (19:30 UTC)
        $this->connection->query(
            'INSERT INTO "step1_tz_diag" VALUES ' .
            "(4, TO_TIMESTAMP_LTZ('2026-12-10 11:30:00.000000000 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM'), " .
            "'2026-12-10 11:30:00.000000000', " .
            "TO_TIMESTAMP_TZ('2026-12-10 11:30:00.000000000 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM')), " .
            "(5, TO_TIMESTAMP_LTZ('2026-12-10 19:30:00.000000000 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM'), " .
            "'2026-12-10 19:30:00.000000000', " .
            "TO_TIMESTAMP_TZ('2026-12-10 19:30:00.000000000 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM'))",
        );

        fwrite(STDERR, "\n=== STEP1_DIAG_START ===\n");
        foreach ($timezones as $tz) {
            $odbcConn->query(sprintf("ALTER SESSION SET TIMEZONE = '%s'", $tz));
            foreach ($cols as $col) {
                $state = $maxVals[$tz][$col];
                $rows = $odbcConn->query(sprintf(
                    'SELECT "id" FROM "step1_tz_diag" WHERE "%s" >= %s ORDER BY "id"',
                    $col,
                    $odbcConn->quote($state),
                ))->fetchAll();
                $ids = array_map(static fn (array $r): int => (int) $r['id'], $rows);
                fwrite(STDERR, sprintf(
                    "STEP1 | tz=%s | col=%s | driver=%s | unload=%s | raw_where_ids=%s\n",
                    $tz,
                    $col,
                    $state,
                    $unloadVals[$tz][$col] ?? 'N/A',
                    json_encode($ids),
                ));
            }
        }
        fwrite(STDERR, "=== STEP1_DIAG_END ===\n");

        $this->assertNotEmpty($maxVals);
    }

    /**
     * @dataProvider timezoneAndTypeProvider
     */
    public function testConsecutiveRunsTimezoneAwareTimestamp(string $timezone, string $columnType): void
    {
        $user = (string) getenv('SNOWFLAKE_DB_USER');
        $this->setUserTimezone($user, $timezone);

        $tableName = 'inc_tz_test';
        $this->connection->query(sprintf(
            'CREATE OR REPLACE TABLE %s ("id" INT, "event_ts" %s(9))',
            QueryBuilder::quoteIdentifier($tableName),
            $columnType,
        ));

        $row3Expr = $columnType === 'TIMESTAMP_TZ'
            ? "TO_TIMESTAMP_TZ('2026-12-10 13:00:59.134567890 +02:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM')"
            : "TO_TIMESTAMP_LTZ('2026-12-10 11:00:59.134567890 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM')";
        $castFn = $columnType === 'TIMESTAMP_TZ' ? 'TO_TIMESTAMP_TZ' : 'TO_TIMESTAMP_LTZ';

        $this->connection->query(sprintf(
            'INSERT INTO %s VALUES ' .
            "(1, %s('2026-12-10 09:30:00.123456789 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM')), " .
            "(2, %s('2026-12-10 10:15:00.500000000 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM')), " .
            '(3, %s)',
            QueryBuilder::quoteIdentifier($tableName),
            $castFn,
            $castFn,
            $row3Expr,
        ));

        // Run 1: no initial state
        $run1 = $this->runExtractor($tableName, 'event_ts', null);
        $this->assertSame([1, 2, 3], $run1['ids']);
        $this->assertSame('2026-12-10 11:00:59.134567890 +00:00', $run1['state']['lastFetchedRow'] ?? null);

        // Insert new rows: row 4 is 30 min after row 3 (would be skipped in America/Los_Angeles without fix)
        $this->connection->query(sprintf(
            'INSERT INTO %s VALUES ' .
            "(4, %s('2026-12-10 11:30:00.000000000 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM')), " .
            "(5, %s('2026-12-10 19:30:00.000000000 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM'))",
            QueryBuilder::quoteIdentifier($tableName),
            $castFn,
            $castFn,
        ));

        // Run 2: with state from Run 1 -> must include only boundary row 3 + new rows 4, 5
        $run2 = $this->runExtractor($tableName, 'event_ts', $run1['state']);
        $this->assertSame([3, 4, 5], $run2['ids']);
        $this->assertSame('2026-12-10 19:30:00.000000000 +00:00', $run2['state']['lastFetchedRow'] ?? null);
    }

    public function timezoneAndTypeProvider(): array
    {
        return [
            'TIMESTAMP_LTZ in Europe/Bratislava' => ['Europe/Bratislava', 'TIMESTAMP_LTZ'],
            'TIMESTAMP_LTZ in America/Los_Angeles' => ['America/Los_Angeles', 'TIMESTAMP_LTZ'],
            'TIMESTAMP_LTZ in UTC' => ['UTC', 'TIMESTAMP_LTZ'],
            'TIMESTAMP_TZ in Europe/Bratislava' => ['Europe/Bratislava', 'TIMESTAMP_TZ'],
            'TIMESTAMP_TZ in America/Los_Angeles' => ['America/Los_Angeles', 'TIMESTAMP_TZ'],
            'TIMESTAMP_TZ in UTC' => ['UTC', 'TIMESTAMP_TZ'],
        ];
    }

    /**
     * @dataProvider limitTimezoneProvider
     */
    public function testIncrementalFetchingLimitWithTimestampTz(string $timezone, string $columnType): void
    {
        $user = (string) getenv('SNOWFLAKE_DB_USER');
        $this->setUserTimezone($user, $timezone);

        $tableName = 'inc_tz_limit_test';
        $this->connection->query(sprintf(
            'CREATE OR REPLACE TABLE %s ("id" INT, "event_ts" %s(9))',
            QueryBuilder::quoteIdentifier($tableName),
            $columnType,
        ));

        $castFn = $columnType === 'TIMESTAMP_TZ' ? 'TO_TIMESTAMP_TZ' : 'TO_TIMESTAMP_LTZ';
        $this->connection->query(sprintf(
            'INSERT INTO %s VALUES ' .
            "(1, %s('2026-12-10 09:00:00.000000001 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM')), " .
            "(2, %s('2026-12-10 10:00:00.000000002 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM')), " .
            "(3, %s('2026-12-10 11:00:00.000000003 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM')), " .
            "(4, %s('2026-12-10 11:30:00.000000004 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM')), " .
            "(5, %s('2026-12-10 12:00:00.000000005 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM'))",
            QueryBuilder::quoteIdentifier($tableName),
            $castFn,
            $castFn,
            $castFn,
            $castFn,
            $castFn,
        ));

        $run1 = $this->runExtractor($tableName, 'event_ts', null, 3);
        $this->assertSame([1, 2, 3], $run1['ids']);
        $this->assertSame('2026-12-10 11:00:00.000000003 +00:00', $run1['state']['lastFetchedRow'] ?? null);

        $run2 = $this->runExtractor($tableName, 'event_ts', $run1['state'], 3);
        $this->assertSame([3, 4, 5], $run2['ids']);
        $this->assertSame('2026-12-10 12:00:00.000000005 +00:00', $run2['state']['lastFetchedRow'] ?? null);
    }

    public function limitTimezoneProvider(): array
    {
        return [
            'TIMESTAMP_LTZ limit in Europe/Bratislava' => ['Europe/Bratislava', 'TIMESTAMP_LTZ'],
            'TIMESTAMP_LTZ limit in America/Los_Angeles' => ['America/Los_Angeles', 'TIMESTAMP_LTZ'],
            'TIMESTAMP_TZ limit in Europe/Bratislava' => ['Europe/Bratislava', 'TIMESTAMP_TZ'],
        ];
    }

    /**
     * @dataProvider legacyUpgradeProvider
     */
    public function testUpgradeFromLegacyOffsetLessState(string $timezone): void
    {
        $user = (string) getenv('SNOWFLAKE_DB_USER');
        $this->setUserTimezone($user, $timezone);

        $tableName = 'inc_tz_legacy_test';
        $this->connection->query(sprintf(
            'CREATE OR REPLACE TABLE %s ("id" INT, "event_ts" TIMESTAMP_LTZ(9))',
            QueryBuilder::quoteIdentifier($tableName),
        ));

        $this->connection->query(sprintf(
            'INSERT INTO %s VALUES ' .
            "(1, TO_TIMESTAMP_LTZ('2026-12-10 09:30:00.000000000 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM')), " .
            "(2, TO_TIMESTAMP_LTZ('2026-12-10 10:15:00.000000000 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM')), " .
            "(3, TO_TIMESTAMP_LTZ('2026-12-10 11:00:59.134567890 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM')), " .
            "(4, TO_TIMESTAMP_LTZ('2026-12-10 11:30:00.000000000 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM')), " .
            "(5, TO_TIMESTAMP_LTZ('2026-12-10 19:30:00.000000000 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM'))",
            QueryBuilder::quoteIdentifier($tableName),
        ));

        // Legacy state written by pre-fix extractor: UTC wall-clock without offset, microsecond precision
        $legacyState = ['lastFetchedRow' => '2026-12-10 11:00:59.134567'];

        $run = $this->runExtractor($tableName, 'event_ts', $legacyState);
        $this->assertSame([3, 4, 5], $run['ids']);
        $this->assertSame('2026-12-10 19:30:00.000000000 +00:00', $run['state']['lastFetchedRow'] ?? null);
    }

    public function legacyUpgradeProvider(): array
    {
        return [
            'Europe/Bratislava' => ['Europe/Bratislava'],
            'America/Los_Angeles' => ['America/Los_Angeles'],
        ];
    }

    public function testDstTransitionsInEuropeBratislava(): void
    {
        $user = (string) getenv('SNOWFLAKE_DB_USER');
        $this->setUserTimezone($user, 'Europe/Bratislava');

        // Spring forward: 2026-03-29 01:59:59 CET (+01:00) -> 03:00:00 CEST (+02:00)
        $springTable = 'inc_dst_spring';
        $this->connection->query(sprintf(
            'CREATE OR REPLACE TABLE %s ("id" INT, "event_ts" TIMESTAMP_LTZ(9))',
            QueryBuilder::quoteIdentifier($springTable),
        ));
        $this->connection->query(sprintf(
            'INSERT INTO %s VALUES ' .
            "(1, TO_TIMESTAMP_LTZ('2026-03-29 00:30:00.000000000 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM')), " .
            "(2, TO_TIMESTAMP_LTZ('2026-03-29 00:59:59.999999999 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM'))",
            QueryBuilder::quoteIdentifier($springTable),
        ));

        $springRun1 = $this->runExtractor($springTable, 'event_ts', null);
        $this->assertSame([1, 2], $springRun1['ids']);
        $this->assertSame('2026-03-29 00:59:59.999999999 +00:00', $springRun1['state']['lastFetchedRow'] ?? null);

        $this->connection->query(sprintf(
            'INSERT INTO %s VALUES ' .
            "(3, TO_TIMESTAMP_LTZ('2026-03-29 01:00:00.000000000 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM'))",
            QueryBuilder::quoteIdentifier($springTable),
        ));

        $springRun2 = $this->runExtractor($springTable, 'event_ts', $springRun1['state']);
        $this->assertSame([2, 3], $springRun2['ids']);

        // Fall back: 2026-10-25 02:30 CEST (+02:00 = 00:30 UTC) vs 02:30 CET (+01:00 = 01:30 UTC)
        $fallTable = 'inc_dst_fall';
        $this->connection->query(sprintf(
            'CREATE OR REPLACE TABLE %s ("id" INT, "event_ts" TIMESTAMP_LTZ(9))',
            QueryBuilder::quoteIdentifier($fallTable),
        ));
        $this->connection->query(sprintf(
            'INSERT INTO %s VALUES ' .
            "(1, TO_TIMESTAMP_LTZ('2026-10-25 00:15:00.000000000 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM')), " .
            "(2, TO_TIMESTAMP_LTZ('2026-10-25 00:30:00.000000000 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM'))",
            QueryBuilder::quoteIdentifier($fallTable),
        ));

        $fallRun1 = $this->runExtractor($fallTable, 'event_ts', null);
        $this->assertSame([1, 2], $fallRun1['ids']);
        $this->assertSame('2026-10-25 00:30:00.000000000 +00:00', $fallRun1['state']['lastFetchedRow'] ?? null);

        $this->connection->query(sprintf(
            'INSERT INTO %s VALUES ' .
            "(3, TO_TIMESTAMP_LTZ('2026-10-25 01:30:00.000000000 +00:00', 'YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM'))",
            QueryBuilder::quoteIdentifier($fallTable),
        ));

        $fallRun2 = $this->runExtractor($fallTable, 'event_ts', $fallRun1['state']);
        $this->assertSame([2, 3], $fallRun2['ids']);
        $this->assertSame('2026-10-25 01:30:00.000000000 +00:00', $fallRun2['state']['lastFetchedRow'] ?? null);
    }

    public function testRegressionNtzDateAndIntegerColumns(): void
    {
        $user = (string) getenv('SNOWFLAKE_DB_USER');
        $this->setUserTimezone($user, 'Europe/Bratislava');

        // TIMESTAMP_NTZ
        $ntzTable = 'inc_reg_ntz';
        $this->connection->query(sprintf(
            'CREATE OR REPLACE TABLE %s ("id" INT, "ts_ntz" TIMESTAMP_NTZ)',
            QueryBuilder::quoteIdentifier($ntzTable),
        ));
        $this->connection->query(sprintf(
            "INSERT INTO %s VALUES (1, '2026-12-10 09:30:00'), (2, '2026-12-10 11:00:59')",
            QueryBuilder::quoteIdentifier($ntzTable),
        ));
        $ntzRun1 = $this->runExtractor($ntzTable, 'ts_ntz', null);
        $this->assertSame([1, 2], $ntzRun1['ids']);
        $this->assertSame('2026-12-10 11:00:59', $ntzRun1['state']['lastFetchedRow'] ?? null);

        $this->connection->query(sprintf(
            "INSERT INTO %s VALUES (3, '2026-12-10 11:30:00')",
            QueryBuilder::quoteIdentifier($ntzTable),
        ));
        $ntzRun2 = $this->runExtractor($ntzTable, 'ts_ntz', $ntzRun1['state']);
        $this->assertSame([2, 3], $ntzRun2['ids']);

        // DATE
        $dateTable = 'inc_reg_date';
        $this->connection->query(sprintf(
            'CREATE OR REPLACE TABLE %s ("id" INT, "event_date" DATE)',
            QueryBuilder::quoteIdentifier($dateTable),
        ));
        $this->connection->query(sprintf(
            "INSERT INTO %s VALUES (1, '2026-12-09'), (2, '2026-12-10')",
            QueryBuilder::quoteIdentifier($dateTable),
        ));
        $dateRun1 = $this->runExtractor($dateTable, 'event_date', null);
        $this->assertSame([1, 2], $dateRun1['ids']);
        $this->assertSame('2026-12-10', $dateRun1['state']['lastFetchedRow'] ?? null);

        $this->connection->query(sprintf(
            "INSERT INTO %s VALUES (3, '2026-12-11')",
            QueryBuilder::quoteIdentifier($dateTable),
        ));
        $dateRun2 = $this->runExtractor($dateTable, 'event_date', $dateRun1['state']);
        $this->assertSame([2, 3], $dateRun2['ids']);

        // INTEGER
        $intTable = 'inc_reg_int';
        $this->connection->query(sprintf(
            'CREATE OR REPLACE TABLE %s ("id" INT, "seq_num" INT)',
            QueryBuilder::quoteIdentifier($intTable),
        ));
        $this->connection->query(sprintf(
            'INSERT INTO %s VALUES (1, 10), (2, 20)',
            QueryBuilder::quoteIdentifier($intTable),
        ));
        $intRun1 = $this->runExtractor($intTable, 'seq_num', null);
        $this->assertSame([1, 2], $intRun1['ids']);
        $this->assertSame('20', $intRun1['state']['lastFetchedRow'] ?? null);

        $this->connection->query(sprintf(
            'INSERT INTO %s VALUES (3, 30)',
            QueryBuilder::quoteIdentifier($intTable),
        ));
        $intRun2 = $this->runExtractor($intTable, 'seq_num', $intRun1['state']);
        $this->assertSame([2, 3], $intRun2['ids']);
    }

    /**
     * @param array<string, mixed>|null $inState
     * @return array{ids: list<int>, state: array<string, mixed>}
     */
    private function runExtractor(
        string $tableName,
        string $incrementalColumn,
        ?array $inState,
        ?int $limit = null,
    ): array {
        $dataDir = $this->temp->getTmpFolder() . '/run_' . uniqid('', true);
        $fs = new Filesystem();
        $fs->mkdir([$dataDir . '/in', $dataDir . '/out/tables']);

        $config = $this->getIncrementalConfig();
        $config['parameters']['name'] = $tableName;
        $config['parameters']['outputTable'] = 'in.c-main.' . $tableName;
        $config['parameters']['primaryKey'] = [];
        $config['parameters']['incrementalFetchingColumn'] = $incrementalColumn;
        $config['parameters']['table']['tableName'] = $tableName;
        if ($limit !== null) {
            $config['parameters']['incrementalFetchingLimit'] = $limit;
        }
        JsonHelper::writeFile($dataDir . '/config.json', $config);

        if ($inState !== null) {
            JsonHelper::writeFile($dataDir . '/in/state.json', $inState);
        }

        putenv('KBC_DATADIR=' . $dataDir);
        $app = new SnowflakeApplication(new TestLogger());
        $app->execute();

        $outTableDir = $dataDir . '/out/tables/in.c-main.' . $tableName . '.csv.gz';
        $csv = $this->readExportedCsv($outTableDir);
        $ids = [];
        foreach (explode("\n", trim($csv)) as $line) {
            if ($line === '') {
                continue;
            }
            $fields = str_getcsv($line);
            $ids[] = (int) $fields[0];
        }
        sort($ids);

        /** @var array<string, mixed> $outState */
        $outState = file_exists($dataDir . '/out/state.json')
            ? JsonHelper::readFile($dataDir . '/out/state.json')
            : [];

        return [
            'ids' => $ids,
            'state' => $outState,
        ];
    }

    private function readExportedCsv(string $dir): string
    {
        $files = glob($dir . '/*.csv.gz');
        if ($files === false) {
            return '';
        }
        sort($files);
        $content = '';
        foreach ($files as $file) {
            $decoded = gzdecode((string) file_get_contents($file));
            if ($decoded !== false) {
                $content .= $decoded;
            }
        }
        return $content;
    }

    private function getUserTimezone(string $user): ?string
    {
        $rows = $this->connection->fetchAll(sprintf(
            'SHOW PARAMETERS LIKE \'TIMEZONE\' IN USER %s;',
            QueryBuilder::quoteIdentifier($user),
        ));
        foreach ($rows as $row) {
            if (($row['key'] ?? '') === 'TIMEZONE' && ($row['level'] ?? '') === 'USER') {
                return (string) $row['value'];
            }
        }
        return null;
    }

    private function setUserTimezone(string $user, string $timezone): void
    {
        $this->connection->query(sprintf(
            'ALTER USER %s SET TIMEZONE = %s;',
            QueryBuilder::quoteIdentifier($user),
            QueryBuilder::quote($timezone),
        ));
    }

    private function restoreUserTimezone(string $user, ?string $timezone): void
    {
        if ($timezone !== null && $timezone !== '') {
            $this->setUserTimezone($user, $timezone);
        } else {
            $this->connection->query(sprintf(
                'ALTER USER %s UNSET TIMEZONE;',
                QueryBuilder::quoteIdentifier($user),
            ));
        }
    }
}
