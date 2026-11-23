<?php

declare(strict_types=1);

namespace Keboola\DbExtractor\TraitTests;

use PDO;
use PDOException;
use RuntimeException;

trait CdcTrait
{
    use QuoteIdentifierTrait;

    protected PDO $connection;

    public function resetCdcOnDatabase(): void
    {
        $this->connection->exec('EXECUTE sys.sp_cdc_disable_db;');
        $this->connection->exec('EXECUTE sys.sp_cdc_enable_db;');
    }

    public function enableCdcOnTable(string $tableName): void
    {
        $this->connection->exec(sprintf(
            "EXEC sys.sp_cdc_enable_table @source_schema = 'dbo', @source_name = '%s', @role_name = NULL, " .
            "@filegroup_name = N'PRIMARY', @supports_net_changes = 1;",
            $tableName,
        ));
    }

    public function disableCdcOnTable(string $tableName): void
    {
        $this->connection->exec(sprintf(
            "EXEC sys.sp_cdc_disable_table @source_schema = 'dbo', @source_name = '%s', @capture_instance = 'all';",
            $tableName,
        ));
    }

    public function removeCdcCaptureJob(): void
    {
        try {
            $this->connection->exec("EXEC sys.sp_cdc_stop_job @job_type = N'capture';");
        } catch (PDOException $e) {
            // sp_cdc_enable_table starts the capture job asynchronously, so it may not be running yet
            if (!str_contains($e->getMessage(), 'not currently running')) {
                throw $e;
            }
        }
        // A stopped job that has not started yet would still start later, a dropped one cannot
        $this->connection->exec("EXEC sys.sp_cdc_drop_job @job_type = N'capture';");
    }

    /**
     * The capture job reads the transaction log asynchronously, so a change reaches the change table later.
     */
    public function waitForCdcChanges(string $captureInstance, int $expectedRows, int $timeoutSeconds = 60): void
    {
        $deadline = time() + $timeoutSeconds;
        do {
            /** @var \PDOStatement $stmt */
            $stmt = $this->connection->query(sprintf(
                'SELECT COUNT(*) FROM [cdc].%s',
                $this->quoteIdentifier($captureInstance . '_CT'),
            ));
            $count = $stmt->fetchColumn();
            if (is_numeric($count) && (int) $count >= $expectedRows) {
                return;
            }
            sleep(1);
        } while (time() < $deadline);

        throw new RuntimeException(sprintf(
            'The CDC capture job did not write %d rows for capture instance "%s" within %d seconds.',
            $expectedRows,
            $captureInstance,
            $timeoutSeconds,
        ));
    }

    public function getServerTime(): string
    {
        /** @var \PDOStatement $stmt */
        $stmt = $this->connection->query('SELECT CONVERT(VARCHAR(23), GETDATE(), 121)');
        $serverTime = $stmt->fetchColumn();
        assert(is_string($serverTime));
        return $serverTime;
    }

    /**
     * The state a successful CDC run stores: the commit time of the newest row in cdc.lsn_time_mapping.
     */
    public function getLastMappedTime(): string
    {
        /** @var \PDOStatement $stmt */
        $stmt = $this->connection->query(
            'SELECT CONVERT(VARCHAR(23), sys.fn_cdc_map_lsn_to_time(sys.fn_cdc_get_max_lsn()), 121)',
        );
        $time = $stmt->fetchColumn();
        assert(is_string($time));
        return $time;
    }

    /**
     * What CDC retention cleanup leaves behind: only the newest change of the capture instance stays in
     * the change table, and cdc.lsn_time_mapping keeps the rows from that change onwards.
     */
    public function removeCdcHistoryBeforeLastChange(string $captureInstance): void
    {
        $this->connection->exec(sprintf(
            'DECLARE @lwm binary(10) = (SELECT MAX([__$start_lsn]) FROM [cdc].%s); '
                . "EXEC sys.sp_cdc_cleanup_change_table @capture_instance = '%s', @low_water_mark = @lwm, "
                . '@threshold = 5000; '
                . 'DELETE FROM [cdc].[lsn_time_mapping] WHERE [start_lsn] < @lwm;',
            $this->quoteIdentifier($captureInstance . '_CT'),
            $captureInstance,
        ));
    }

    /**
     * Guards a fixture that needs a retention gap: no mapping row may exist at or before the stored time.
     */
    public function assertNoMappingAtOrBefore(string $time): void
    {
        /** @var \PDOStatement $stmt */
        $stmt = $this->connection->query(sprintf(
            "SELECT sys.fn_cdc_map_time_to_lsn('largest less than or equal', '%s')",
            $time,
        ));
        if ($stmt->fetchColumn() !== null) {
            throw new RuntimeException(sprintf(
                'A mapping row at or before "%s" still exists, the fixture does not reproduce a retention gap.',
                $time,
            ));
        }
    }
}
