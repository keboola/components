<?php

declare(strict_types=1);

namespace Keboola\DbWriter\Writer;

use Keboola\DbWriter\Exception\UserException;
use Keboola\DbWriterAdapter\DescriptionWriteAdapter;
use Keboola\DbWriterAdapter\PDO\PdoWriteAdapter;
use Keboola\DbWriterAdapter\ValueObject\TableDescriptions;
use Keboola\DbWriterConfig\Configuration\ValueObject\ExportConfig;
use Keboola\DbWriterConfig\Exception\PropertyNotSetException;

/**
 * @property MySQLQueryBuilder $queryBuilder
 * @property MySQLConnection $connection
 */
class MySQLWriteAdapter extends PdoWriteAdapter implements DescriptionWriteAdapter
{
    private const TABLE_COMMENT_MAX_LENGTH = 2048;

    private const COLUMN_COMMENT_MAX_LENGTH = 1024;

    private const SPATIAL_TYPE_PATTERN = '/^(geometry|point|linestring|polygon|multipoint|multilinestring'
        . '|multipolygon|geometrycollection)$/i';

    private const BINARY_TYPE_PATTERN = '/^((var)?binary|(tiny|medium|long)?blob)\b/i';

    public const LOCK_WAIT_TIMEOUT_SECONDS = 10;

    // The connection retries a failed query by default, which would multiply the lock wait.
    private const DDL_MAX_RETRIES = 1;

    private const FOUR_BYTE_CHARACTER_REPLACEMENT = "\u{FFFD}";

    /**
     * @throws UserException
     * @throws PropertyNotSetException
     */
    public function upsert(ExportConfig $exportConfig, string $stageTableName): void
    {
        $this->logger->info(sprintf(
            'Upserting data into table "%s"',
            $exportConfig->getDbName(),
        ));

        if ($exportConfig->hasPrimaryKey()) {
            $this->checkIfPrimaryKeysExist($exportConfig);
            $this->connection->exec(
                $this->queryBuilder->upsertWithPrimaryKeys($this->connection, $exportConfig, $stageTableName),
            );
        } else {
            $this->connection->exec(
                $this->queryBuilder->upsertWithoutPrimaryKeys($this->connection, $exportConfig, $stageTableName),
            );
        }
        $this->logger->info(sprintf(
            'Upserted data into table "%s"',
            $exportConfig->getDbName(),
        ));
    }

    /**
     * @throws UserException|PropertyNotSetException
     */
    private function checkIfPrimaryKeysExist(ExportConfig $exportConfig): void
    {
        $dbPrimaryKeys = array_map(
            fn(array $row) => $row['Column_name'],
            $this->connection->fetchAll(
                $this->queryBuilder->getPrimaryKeysQuery($this->connection, $exportConfig->getDbName()),
                5,
            ),
        );
        $configKeys = $exportConfig->getPrimaryKey();
        sort($dbPrimaryKeys);
        sort($configKeys);

        if ($dbPrimaryKeys !== $configKeys) {
            throw new UserException(sprintf(
                'Primary key(s) in configuration does NOT match with keys in DB table.' . PHP_EOL
                . 'Keys in configuration: %s' . PHP_EOL
                . 'Keys in DB table: %s',
                implode(',', $configKeys),
                implode(',', $dbPrimaryKeys),
            ));
        }
    }

    public function validateTable(string $tableName, array $items): void
    {
        // Don't validate table column types for MySQL - for BC reasons
    }

    public function drop(string $tableName): void
    {
        if (!$this->tableExists($tableName)) {
            return;
        }
        parent::drop($tableName);
    }

    public function applyDescriptions(string $tableName, TableDescriptions $descriptions): void
    {
        $tableComment = $descriptions->getTable();
        if ($tableComment !== null && $tableComment !== '') {
            $target = sprintf('table "%s"', $tableName);
            $tableComment = $this->truncateComment(
                $this->replaceFourByteCharacters($tableComment, $target),
                self::TABLE_COMMENT_MAX_LENGTH,
                $target,
            );
            // Skip the DDL when the stored comment already matches - ALTER TABLE needs an exclusive
            // metadata lock, so an incremental load must not issue it on every run.
            if ($this->fetchTableComment($tableName) !== $tableComment) {
                $this->logger->info(sprintf('Setting comment on table "%s"', $tableName));
                $this->execDdl($this->queryBuilder->tableCommentQueryStatement(
                    $this->connection,
                    $tableName,
                    $tableComment,
                ));
            }
        }

        $columnComments = $descriptions->getColumns();
        if ($columnComments === []) {
            return;
        }

        $definitions = [];
        foreach ($this->fetchColumnDefinitions($tableName) as $definition) {
            // MySQL column names are case-insensitive.
            $definitions[mb_strtolower($definition['COLUMN_NAME'])] = $definition;
        }
        $isMariaDb = $this->isMariaDb();
        $checkedColumns = $isMariaDb ? $this->fetchColumnsWithCheckConstraint($tableName) : [];

        $columns = [];
        $columnNames = [];
        foreach ($columnComments as $columnName => $comment) {
            $columnName = (string) $columnName;
            $definition = $definitions[mb_strtolower($columnName)] ?? null;
            if ($definition === null) {
                $this->logger->warning(sprintf(
                    'Column "%s" was not found in table "%s", its description was not written.',
                    $columnName,
                    $tableName,
                ));
                continue;
            }
            if (preg_match('/\b(VIRTUAL|STORED|PERSISTENT) GENERATED\b/i', (string) $definition['EXTRA'])) {
                $this->logger->warning(sprintf(
                    'Column "%s" in table "%s" is a generated column, its description was not written.',
                    $columnName,
                    $tableName,
                ));
                continue;
            }
            // INFORMATION_SCHEMA.COLUMNS.COLUMN_TYPE does not carry the SRID of a spatial column,
            // so restating the definition would silently drop it.
            if (preg_match(self::SPATIAL_TYPE_PATTERN, $definition['COLUMN_TYPE'])) {
                $this->logger->warning(sprintf(
                    'Column "%s" in table "%s" is a spatial column, its description was not written.',
                    $columnName,
                    $tableName,
                ));
                continue;
            }
            // A MariaDB column-level CHECK (also the json_valid() check of a JSON column) is not in
            // INFORMATION_SCHEMA.COLUMNS, so restating the definition would drop it - and a JSON column
            // would be rebuilt as LONGTEXT with a full table copy.
            if (isset($checkedColumns[mb_strtolower($columnName)])) {
                $this->logger->warning(sprintf(
                    'Column "%s" in table "%s" has a CHECK constraint, its description was not written.',
                    $columnName,
                    $tableName,
                ));
                continue;
            }
            // INFORMATION_SCHEMA.COLUMNS.COLUMN_DEFAULT cannot represent every binary default
            // (bytes after 0x00 are cut, non-UTF-8 bytes are replaced), so restating it could change it.
            if (preg_match(self::BINARY_TYPE_PATTERN, $definition['COLUMN_TYPE'])
                && !$this->isNullDefault($definition['COLUMN_DEFAULT'], $isMariaDb)
            ) {
                $this->logger->warning(sprintf(
                    'Column "%s" in table "%s" is a binary column with a default value, '
                    . 'its description was not written.',
                    $columnName,
                    $tableName,
                ));
                continue;
            }

            $target = sprintf('column "%s" in table "%s"', $columnName, $tableName);
            $comment = $this->truncateComment(
                $this->replaceFourByteCharacters($comment, $target),
                self::COLUMN_COMMENT_MAX_LENGTH,
                $target,
            );
            if ($definition['COLUMN_COMMENT'] === $comment) {
                continue;
            }

            $columnNames[] = $columnName;
            $columns[$definition['COLUMN_NAME']] = [
                'definition' => $this->queryBuilder->columnDefinition($this->connection, $definition, $isMariaDb),
                'comment' => $comment,
            ];
        }

        if ($columns === []) {
            return;
        }
        foreach ($columnNames as $columnName) {
            $this->logger->info(sprintf('Setting comment on column "%s" in table "%s"', $columnName, $tableName));
        }
        $this->execDdl(
            $this->queryBuilder->modifyColumnCommentsQueryStatement($this->connection, $tableName, $columns),
        );
    }

    private function isNullDefault(?string $default, bool $isMariaDb): bool
    {
        // MariaDB returns the word NULL for a NULL default.
        return $default === null || ($isMariaDb && strtoupper($default) === 'NULL');
    }

    /**
     * @return array<string, true> lowercased names of columns with a column-level CHECK constraint
     */
    private function fetchColumnsWithCheckConstraint(string $tableName): array
    {
        /** @var array{CONSTRAINT_NAME: string}[] $rows */
        $rows = $this->connection->fetchAll(
            $this->queryBuilder->columnCheckConstraintsQueryStatement($this->connection, $tableName),
        );
        $columns = [];
        foreach ($rows as $row) {
            // MariaDB names a column-level constraint after its column.
            $columns[mb_strtolower($row['CONSTRAINT_NAME'])] = true;
        }
        return $columns;
    }

    /**
     * Runs a comment DDL with a short metadata-lock wait, so that a table busy with a long
     * running query makes the comment fail fast instead of blocking every query behind it.
     */
    private function execDdl(string $sql): void
    {
        /** @var array{value: ?string}[] $rows */
        $rows = $this->connection->fetchAll('SELECT @@SESSION.lock_wait_timeout AS value');
        $previous = $rows[0]['value'] ?? null;
        $this->connection->exec(sprintf('SET SESSION lock_wait_timeout = %d', self::LOCK_WAIT_TIMEOUT_SECONDS));
        try {
            $this->connection->exec($sql, self::DDL_MAX_RETRIES);
        } finally {
            if ($previous !== null) {
                $this->connection->exec(sprintf('SET SESSION lock_wait_timeout = %d', (int) $previous));
            }
        }
    }

    private function fetchTableComment(string $tableName): ?string
    {
        /** @var array{TABLE_COMMENT: ?string}[] $rows */
        $rows = $this->connection->fetchAll(
            $this->queryBuilder->tableCommentSelectQueryStatement($this->connection, $tableName),
        );
        return $rows[0]['TABLE_COMMENT'] ?? null;
    }

    /**
     * @return array{
     *     COLUMN_NAME: string,
     *     COLUMN_TYPE: string,
     *     IS_NULLABLE: string,
     *     COLUMN_DEFAULT: ?string,
     *     EXTRA: ?string,
     *     CHARACTER_SET_NAME: ?string,
     *     COLLATION_NAME: ?string,
     *     COLUMN_COMMENT: ?string,
     *     TABLE_COLLATION: ?string,
     * }[]
     */
    private function fetchColumnDefinitions(string $tableName): array
    {
        /** @var array{
         *     COLUMN_NAME: string,
         *     COLUMN_TYPE: string,
         *     IS_NULLABLE: string,
         *     COLUMN_DEFAULT: ?string,
         *     EXTRA: ?string,
         *     CHARACTER_SET_NAME: ?string,
         *     COLLATION_NAME: ?string,
         *     COLUMN_COMMENT: ?string,
         *     TABLE_COLLATION: ?string,
         * }[] $rows
         */
        $rows = $this->connection->fetchAll(
            $this->queryBuilder->columnDefinitionsQueryStatement($this->connection, $tableName),
        );
        return $rows;
    }

    private function isMariaDb(): bool
    {
        /** @var array{version: string}[] $rows */
        $rows = $this->connection->fetchAll('SELECT VERSION() AS version');
        return str_contains(strtolower($rows[0]['version'] ?? ''), 'mariadb');
    }

    /**
     * MySQL stores comments as utf8mb3: a 4-byte character becomes "?", or fails the ALTER on a utf8 connection.
     */
    private function replaceFourByteCharacters(string $comment, string $target): string
    {
        $replaced = preg_replace('/[\x{10000}-\x{10FFFF}]/u', self::FOUR_BYTE_CHARACTER_REPLACEMENT, $comment);
        if ($replaced === null || $replaced === $comment) {
            return $comment;
        }
        $this->logger->warning(sprintf(
            'Description of %s contains 4-byte characters (such as emoji) that MySQL cannot store in a comment, '
            . 'they were replaced with "%s".',
            $target,
            self::FOUR_BYTE_CHARACTER_REPLACEMENT,
        ));
        return $replaced;
    }

    private function truncateComment(string $comment, int $maxLength, string $target): string
    {
        if (mb_strlen($comment) <= $maxLength) {
            return $comment;
        }
        $this->logger->warning(sprintf(
            'Description of %s is longer than %d characters, it was truncated.',
            $target,
            $maxLength,
        ));
        return mb_substr($comment, 0, $maxLength);
    }
}
