<?php

declare(strict_types=1);

namespace Keboola\DbWriter\Writer;

use Keboola\DbWriter\Configuration\ValueObject\SnowflakeDatabaseConfig;
use Keboola\DbWriterAdapter\Connection\Connection;
use Keboola\DbWriterAdapter\Query\DefaultQueryBuilder;
use Keboola\DbWriterConfig\Configuration\ValueObject\ExportConfig;
use Keboola\DbWriterConfig\Configuration\ValueObject\ItemConfig;

class SnowflakeQueryBuilder extends DefaultQueryBuilder
{
    private const TYPES_WITH_SIZE = [
        'number', 'decimal', 'numeric',
        'char', 'character', 'varchar', 'string', 'text', 'binary',
        'time',
        'datetime',
        'timestamp', 'timestamp_ntz', 'timestamp_ltz', 'timestamp_tz',
    ];

    private const ICEBERG_STRING_TYPES = [
        'char', 'character', 'varchar', 'string', 'text', 'nchar', 'nvarchar', 'nvarchar2',
    ];

    private const ICEBERG_MICROSECOND_TYPES = [
        'time', 'datetime', 'timestamp', 'timestamp_ntz', 'timestamp_ltz',
    ];

    private const ICEBERG_DEFAULT_PRECISION = '6';

    public function __construct(readonly private SnowflakeDatabaseConfig $databaseConfig)
    {
    }

    public function createQueryStatement(
        Connection $connection,
        string $tableName,
        bool $isTempTable,
        array $items,
        ?array $primaryKeys = null,
    ): string {
        $itemSqlDefinition = $this->buildItemsSqlDefinition($connection, $items, $primaryKeys);

        return sprintf(
            'CREATE %sTABLE%s %s (%s)',
            $isTempTable ? 'TEMPORARY ' : '',
            !$isTempTable ? ' IF NOT EXISTS' : '',
            $connection->quoteIdentifier($tableName),
            $itemSqlDefinition,
        );
    }

    /**
     * @param ItemConfig[] $items
     * @param string[]|null $primaryKeys
     * @param string[] $partitionBy
     */
    public function createIcebergQueryStatement(
        Connection $connection,
        string $tableName,
        array $items,
        ?array $primaryKeys,
        ?string $externalVolume,
        ?string $baseLocation,
        array $partitionBy,
    ): string {
        $sql = sprintf(
            'CREATE ICEBERG TABLE IF NOT EXISTS %s (%s)',
            $connection->quoteIdentifier($tableName),
            $this->buildItemsSqlDefinition($connection, $items, $primaryKeys, true),
        );
        if ($partitionBy) {
            $sql .= sprintf(' PARTITION BY (%s)', implode(', ', $partitionBy));
        }
        if ($externalVolume !== null) {
            $sql .= sprintf(' EXTERNAL_VOLUME = %s', $connection->quote($externalVolume));
        }
        $sql .= " CATALOG = 'SNOWFLAKE'";
        if ($baseLocation !== null) {
            $sql .= sprintf(' BASE_LOCATION = %s', $connection->quote($baseLocation));
        }
        return $sql;
    }

    /**
     * The staging table of an Iceberg load uses the Iceberg column types, so it accepts and keys the rows as the
     * target stores them.
     *
     * @param ItemConfig[] $items
     * @param string[]|null $primaryKeys
     */
    public function createIcebergStageQueryStatement(
        Connection $connection,
        string $tableName,
        array $items,
        ?array $primaryKeys,
    ): string {
        return sprintf(
            'CREATE TEMPORARY TABLE %s (%s)',
            $connection->quoteIdentifier($tableName),
            $this->buildItemsSqlDefinition($connection, $items, $primaryKeys, true),
        );
    }

    public function isIcebergTableQueryStatement(Connection $connection, string $tableName): string
    {
        return sprintf(
            'SELECT IS_ICEBERG FROM INFORMATION_SCHEMA.TABLES'
            . ' WHERE TABLE_NAME = %s AND TABLE_SCHEMA = %s AND TABLE_CATALOG = %s',
            $connection->quote($tableName),
            $connection->quote($this->databaseConfig->getSchema()),
            $connection->quote($this->databaseConfig->getDatabase()),
        );
    }

    /**
     * @param ItemConfig[] $items
     */
    public function insertOverwriteQueryStatement(
        Connection $connection,
        string $targetTableName,
        string $sourceTableName,
        array $items,
    ): string {
        $columns = implode(', ', array_map(
            fn(ItemConfig $item) => $connection->quoteIdentifier($item->getDbName()),
            array_filter($items, fn(ItemConfig $item) => strtolower($item->getType()) !== 'ignore'),
        ));
        return sprintf(
            'INSERT OVERWRITE INTO %s (%s) SELECT %s FROM %s',
            $this->getTableNameWithSchema($connection, $targetTableName),
            $columns,
            $columns,
            $this->getTableNameWithSchema($connection, $sourceTableName),
        );
    }

    public function dropStageStatement(Connection $connection, string $stageName): string
    {
        return sprintf(
            'DROP STAGE IF EXISTS %s',
            $connection->quoteIdentifier($stageName),
        );
    }

    public function tableExistsQueryStatement(Connection $connection, string $tableName): string
    {
        return sprintf(
            '
                SELECT *
                FROM INFORMATION_SCHEMA.TABLES
                WHERE TABLE_NAME = %s
                AND TABLE_SCHEMA = %s
                AND TABLE_CATALOG = %s
            ',
            $connection->quote($tableName),
            $connection->quote($this->databaseConfig->getSchema()),
            $connection->quote($this->databaseConfig->getDatabase()),
        );
    }

    public function addPrimaryKeyQueryStatement(
        Connection $connection,
        string $tableName,
        array $primaryKeys,
        bool $isIceberg = false,
    ): string {
        return sprintf(
            'ALTER %s %s.%s ADD %s',
            $this->alterTableKeyword($isIceberg),
            $connection->quoteIdentifier($this->databaseConfig->getSchema()),
            $connection->quoteIdentifier($tableName),
            $this->buildPrimaryKeysSqlDefinition($connection, $primaryKeys),
        );
    }

    public function upsertUpdateRowsQueryStatement(
        Connection $connection,
        ExportConfig $exportConfig,
        string $stageTableName,
    ): string {
        $sourceTable = $this->getTableNameWithSchema($connection, $stageTableName);
        $targetTable = $this->getTableNameWithSchema($connection, $exportConfig->getDbName());

        $columns = array_map(function ($item) {
            return $item->getDbName();
        }, $exportConfig->getItems());

        // update data
        $joinClauseArr = array_map(fn($item) => sprintf(
            '%s.%s = %s.%s',
            $targetTable,
            $connection->quoteIdentifier($item),
            $sourceTable,
            $connection->quoteIdentifier($item),
        ), $exportConfig->getPrimaryKey());
        $joinClause = implode(' AND ', $joinClauseArr);

        $valuesClauseArr = array_map(fn($item) => sprintf(
            '%s = %s.%s',
            $connection->quoteIdentifier($item),
            $sourceTable,
            $connection->quoteIdentifier($item),
        ), $columns);
        $valuesClause = implode(',', $valuesClauseArr);

        return sprintf(
            'UPDATE %s SET %s FROM %s WHERE %s;',
            $targetTable,
            $valuesClause,
            $sourceTable,
            $joinClause,
        );
    }

    public function upsertDeleteRowsQueryStatement(
        Connection $connection,
        ExportConfig $exportConfig,
        string $stageTableName,
    ): string {
        $sourceTable = $this->getTableNameWithSchema($connection, $stageTableName);
        $targetTable = $this->getTableNameWithSchema($connection, $exportConfig->getDbName());

        $joinClauseArr = array_map(fn($item) => sprintf(
            '%s.%s = %s.%s',
            $targetTable,
            $connection->quoteIdentifier($item),
            $sourceTable,
            $connection->quoteIdentifier($item),
        ), $exportConfig->getPrimaryKey());
        $joinClause = implode(' AND ', $joinClauseArr);

        return sprintf(
            'DELETE FROM %s USING %s WHERE %s',
            $sourceTable,
            $targetTable,
            $joinClause,
        );
    }

    public function tableInfoQueryStatement(Connection $connection, string $dbName): string
    {
        return sprintf(
            'DESCRIBE TABLE %s.%s',
            $connection->quoteIdentifier($this->databaseConfig->getSchema()),
            $connection->quoteIdentifier($dbName),
        );
    }

    public function describeTableColumnsQueryStatement(Connection $connection, string $tableName): string
    {
        return sprintf(
            'SHOW COLUMNS IN %s.%s',
            $connection->quoteIdentifier($this->databaseConfig->getSchema()),
            $connection->quoteIdentifier($tableName),
        );
    }

    public function addUniqueKeyQueryStatement(
        Connection $connection,
        string $tableName,
        string $columnName,
        bool $isIceberg = false,
    ): string {
        return sprintf(
            'ALTER %s %s.%s ADD UNIQUE (%s)',
            $this->alterTableKeyword($isIceberg),
            $connection->quoteIdentifier($this->databaseConfig->getSchema()),
            $connection->quoteIdentifier($tableName),
            $connection->quoteIdentifier($columnName),
        );
    }

    public function addForeignKeyQueryStatement(
        Connection $connection,
        string $tableName,
        string $columnName,
        string $foreignKeyTable,
        string $foreignKeyColumn,
        bool $isIceberg = false,
    ): string {
        return sprintf(
            'ALTER %s %s.%s ADD CONSTRAINT FK_%s_%s FOREIGN KEY (%s) REFERENCES %s.%s(%s)',
            $this->alterTableKeyword($isIceberg),
            $connection->quoteIdentifier($this->databaseConfig->getSchema()),
            $connection->quoteIdentifier($tableName),
            $foreignKeyTable,
            $foreignKeyColumn,
            $connection->quoteIdentifier($columnName),
            $connection->quoteIdentifier($this->databaseConfig->getSchema()),
            $connection->quoteIdentifier($foreignKeyTable),
            $connection->quoteIdentifier($foreignKeyColumn),
        );
    }

    private function buildItemsSqlDefinition(
        Connection $connection,
        array $items,
        ?array $primaryKeys = [],
        bool $isIceberg = false,
    ): string {
        $sqlItems = [];

        /** @var ItemConfig $item */
        foreach ($items as $item) {
            // Normalize type to lowercase for case-insensitive comparisons against TYPES_WITH_SIZE and 'text'
            $normalizedType = strtolower($item->getType());

            if ($normalizedType === 'ignore') {
                continue;
            }
            $sqlItems[] = sprintf(
                '%s %s%s %s %s',
                $connection->quoteIdentifier($item->getDbName()),
                $isIceberg ? $this->icebergTypeName($normalizedType) : strtoupper($normalizedType),
                $isIceberg ? $this->icebergTypeSize($item, $normalizedType) : (
                    $item->hasSize() && in_array($normalizedType, self::TYPES_WITH_SIZE) ?
                        sprintf('(%s)', $item->getSize()) :
                        ''
                ),
                $item->getNullable() ? 'NULL' : 'NOT NULL',
                $item->hasDefault() && $normalizedType !== 'text' ?
                    sprintf(
                        'DEFAULT CAST(%s AS %s)',
                        $connection->quote($item->getDefault()),
                        strtoupper($normalizedType),
                    ) :
                    '',
            );
        }

        // add Primary keys
        if ($primaryKeys) {
            $sqlItems[] = $this->buildPrimaryKeysSqlDefinition($connection, $primaryKeys);
        }
        return implode(', ', $sqlItems);
    }

    private function icebergTypeName(string $normalizedType): string
    {
        // Iceberg has no fixed-length or limited strings; Snowflake accepts only VARCHAR of the maximum length.
        return in_array($normalizedType, self::ICEBERG_STRING_TYPES, true) ? 'VARCHAR' : strtoupper($normalizedType);
    }

    private function icebergTypeSize(ItemConfig $item, string $normalizedType): string
    {
        if (in_array($normalizedType, self::ICEBERG_STRING_TYPES, true)) {
            return '';
        }
        if (in_array($normalizedType, self::ICEBERG_MICROSECOND_TYPES, true)) {
            // Snowflake's default precision 9 is not valid for Iceberg; Iceberg stores microseconds.
            return sprintf('(%s)', $item->hasSize() ? $item->getSize() : self::ICEBERG_DEFAULT_PRECISION);
        }
        return $item->hasSize() && in_array($normalizedType, self::TYPES_WITH_SIZE) ?
            sprintf('(%s)', $item->getSize()) :
            '';
    }

    private function alterTableKeyword(bool $isIceberg): string
    {
        return $isIceberg ? 'ICEBERG TABLE' : 'TABLE';
    }

    private function buildPrimaryKeysSqlDefinition(Connection $connection, array $primaryKeys): string
    {
        $quotedPK = array_map(fn($primaryColumn) => $connection->quoteIdentifier($primaryColumn), $primaryKeys);
        return sprintf(
            'PRIMARY KEY(%s)',
            implode(', ', $quotedPK),
        );
    }

    private function getTableNameWithSchema(Connection $connection, string $tableName): string
    {
        return sprintf(
            '%s.%s',
            $connection->quoteIdentifier($this->databaseConfig->getSchema()),
            $connection->quoteIdentifier($tableName),
        );
    }
}
