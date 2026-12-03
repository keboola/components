<?php

declare(strict_types=1);

namespace Keboola\DbExtractor\Extractor;

use Keboola\DbExtractor\Adapter\Metadata\MetadataProvider;
use Keboola\DbExtractor\Adapter\PDO\PdoConnection;
use Keboola\DbExtractor\Exception\InvalidArgumentException;
use Keboola\DbExtractor\Exception\UserException;
use Keboola\DbExtractor\TableResultFormat\Exception\InvalidStateException;
use Keboola\DbExtractor\TableResultFormat\Metadata\Builder\ColumnBuilder;
use Keboola\DbExtractor\TableResultFormat\Metadata\Builder\MetadataBuilder;
use Keboola\DbExtractor\TableResultFormat\Metadata\Builder\TableBuilder;
use Keboola\DbExtractor\TableResultFormat\Metadata\ValueObject\Table;
use Keboola\DbExtractor\TableResultFormat\Metadata\ValueObject\TableCollection;
use Keboola\DbExtractorConfig\Configuration\ValueObject\InputTable;
use PDOException;

class MySQLMetadataProvider implements MetadataProvider
{
    private PdoConnection $connection;

    private ?string $database;

    /** If false, table and column COMMENTs are not propagated as Storage descriptions */
    private bool $propagateDescriptions;

    /** @var array<string, string[]> lowercase "schema.table" => lowercase names of explicitly configured columns */
    private array $explicitColumns;

    /**
     * @param array<string, string[]> $explicitColumns "schema.table" => columns listed in the configuration
     */
    public function __construct(
        PdoConnection $connection,
        ?string $database,
        bool $propagateDescriptions = true,
        array $explicitColumns = [],
    ) {
        $this->connection = $connection;
        $this->database = $database; // database is optional
        $this->propagateDescriptions = $propagateDescriptions;
        $this->explicitColumns = [];
        foreach ($explicitColumns as $tableId => $columns) {
            $this->explicitColumns[mb_strtolower($tableId)] = array_map('mb_strtolower', $columns);
        }
    }

    public function getTable(InputTable $table): Table
    {
        return $this
            ->listTables([$table])
            ->getByNameAndSchema($table->getName(), $table->getSchema());
    }

    /**
     * @param array|InputTable[] $whitelist
     * @param bool $loadColumns if false, columns metadata are NOT loaded, useful if there are a lot of tables
     */
    public function listTables(array $whitelist = [], bool $loadColumns = true): TableCollection
    {
        /** @var TableBuilder[] $tableBuilders */
        $tableBuilders = [];

        /** @var ColumnBuilder[] $columnBuilders */
        $columnBuilders = [];

        /** @var int[] $autoIncrements */
        $autoIncrements = [];

        // Process tables
        $tableRequiredProperties = ['schema', 'type', 'rowCount'];
        $columnRequiredProperties= ['ordinalPosition', 'nullable'];
        $builder = MetadataBuilder::create($tableRequiredProperties, $columnRequiredProperties);
        foreach ($this->queryTables($whitelist) as $data) {
            $tableId = $data['TABLE_SCHEMA'] . '.' . $data['TABLE_NAME'];
            $tableBuilder = $builder->addTable();
            $tableBuilders[$tableId] = $tableBuilder;

            if ($loadColumns === false) {
                $tableBuilder->setColumnsNotExpected();
            }

            $this->processTableData($tableBuilder, $data);
            $autoIncrements[$tableId] = $data['AUTO_INCREMENT'] ?: null;
        }

        // Process columns
        if ($loadColumns) {
            foreach ($this->queryColumns($whitelist) as $data) {
                $tableId = $data['TABLE_SCHEMA'] . '.' . $data['TABLE_NAME'];
                // Tables and columns are loaded separately.
                // In rare cases, a new table may be created between these requests,
                // ... so the columns from the table are loaded but table not.
                // This conditions prevents error.
                if (isset($tableBuilders[$tableId]) && !$this->isSkippedInvisibleColumn($tableId, $data)) {
                    $columnId = $tableId . '.' . $data['COLUMN_NAME'];
                    $columnBuilder = $tableBuilders[$tableId]->addColumn();
                    $columnBuilders[$columnId] = $columnBuilder;
                    $autoIncrement = isset($autoIncrements[$tableId]) ? (int) $autoIncrements[$tableId] : null;
                    $this->processColumnData($columnBuilder, $data, $autoIncrement);
                }
            }

            foreach ($this->queryConstraints($whitelist) as $data) {
                $columnId = $data['TABLE_SCHEMA'] . '.' . $data['TABLE_NAME'] . '.' . $data['COLUMN_NAME'];
                // Column data may not be available with limited database permissions
                if (isset($columnBuilders[$columnId])) {
                    $this->processConstraintData($columnBuilders[$columnId], $data);
                }
            }
        }

        return $builder->build();
    }

    /**
     * `SELECT *` does not return INVISIBLE columns (MySQL 8.0.23+), so they are left out of the metadata
     * unless the configuration names them explicitly, which makes MySQL return them.
     */
    private function isSkippedInvisibleColumn(string $tableId, array $data): bool
    {
        if (!str_contains(strtoupper((string) $data['EXTRA']), 'INVISIBLE')) {
            return false;
        }

        $explicitColumns = $this->explicitColumns[mb_strtolower($tableId)] ?? [];
        return !in_array(mb_strtolower($data['COLUMN_NAME']), $explicitColumns, true);
    }

    private function processTableData(TableBuilder $builder, array $data): void
    {
        $builder
            ->setName($data['TABLE_NAME'])
            ->setSchema($data['TABLE_SCHEMA'])
            ->setType($data['TABLE_TYPE'])
            ->setRowCount((int) $data['TABLE_ROWS']);

        if ($this->propagateDescriptions) {
            // Empty string and null are both normalized to "no description" by the builder
            $builder->setDescription($this->getTableComment($data));
        }
    }

    /**
     * MySQL has no syntax for commenting a view and reports the literal string "VIEW" in
     * INFORMATION_SCHEMA.TABLES.TABLE_COMMENT for every one of them (verified on MySQL 5.6,
     * 8.4 and 9.1). Taking that value would give every extracted view the description "VIEW",
     * so views are reported as having no table description at all. Their columns keep the
     * comments MySQL copies over from the underlying table.
     */
    private function getTableComment(array $data): ?string
    {
        if (str_contains((string) $data['TABLE_TYPE'], 'VIEW')) {
            return null;
        }

        return $data['TABLE_COMMENT'] ?? null;
    }

    private function processColumnData(ColumnBuilder $builder, array $data, ?int $autoIncrement): void
    {
        // Basic values
        $builder
            ->setName($data['COLUMN_NAME'])
            ->setOrdinalPosition((int) $data['ORDINAL_POSITION'])
            ->setType($data['DATA_TYPE'])
            ->setPrimaryKey($data['COLUMN_KEY'] === 'PRI')
            ->setUniqueKey($data['COLUMN_KEY'] === 'UNI')
            ->setNullable($data['IS_NULLABLE'] === 'YES');

        if ($this->propagateDescriptions) {
            // MySQL returns an empty string for a column without a COMMENT,
            // which the builder normalizes to "no description"
            $builder->setDescription($data['COLUMN_COMMENT']);
        }

        // Default value, if IS_NULLABLE is NO and COLUMN_DEFAULT is null => it means no default value
        if ($data['IS_NULLABLE'] === 'YES' || $data['COLUMN_DEFAULT'] !== null) {
            $builder->setDefault($data['COLUMN_DEFAULT']);
        }

        // Length
        $builder->setLength(
            (string) $data['CHARACTER_MAXIMUM_LENGTH'] ?:
                (
                $data['NUMERIC_SCALE'] > 0 ?
                    $data['NUMERIC_PRECISION'] . ',' . $data['NUMERIC_SCALE'] :
                    (
                        $data['NUMERIC_PRECISION'] ? (string) $data['NUMERIC_PRECISION'] : ''
                    )
                ),
        );

        // Auto increment
        if ($data['EXTRA'] === 'auto_increment' && $autoIncrement !== null) {
            $builder->setAutoIncrementValue($autoIncrement);
        }
    }

    private function processConstraintData(ColumnBuilder $builder, array $data): void
    {
        // Foreign key
        if (isset($data['REFERENCED_TABLE_NAME'])) {
            try {
                $builder
                    ->addForeignKey()
                    ->setName($data['CONSTRAINT_NAME'])
                    ->setRefSchema($data['REFERENCED_TABLE_SCHEMA'])
                    ->setRefTable($data['REFERENCED_TABLE_NAME'])
                    ->setRefColumn($data['REFERENCED_COLUMN_NAME']);
            } catch (InvalidStateException $e) {
                // In MySQL, one column can have multiple foreign keys, it is useless, but possible.
                // Ignore second foreign key, metadata and manifest expect max one FK.
            }
        }

        // Constraints
        if (isset($data['CONSTRAINT_NAME'])) {
            $builder->addConstraint($data['CONSTRAINT_NAME']);
        }
    }

    /**
     * @param array|InputTable[] $whitelist
     */
    private function queryTables(array $whitelist = []): iterable
    {
        // Build query, REF: https://dev.mysql.com/doc/refman/8.0/en/tables-table.html
        $sql = [];
        $sql[] = 'SELECT *';
        $sql[] = 'FROM INFORMATION_SCHEMA.TABLES as c';

        $this->addTableSchemaWhereConditions($sql, $whitelist);

        $sql[] = 'ORDER BY TABLE_SCHEMA, TABLE_NAME';

        // Run query
        return $this->queryAndFetchAll(implode(' ', $sql));
    }

    /**
     * @param array|InputTable[] $whitelist
     */
    private function queryColumns(?array $whitelist = null): iterable
    {
        // Build query, REF: https://dev.mysql.com/doc/refman/5.1/en/columns-table.html
        $sql = [];
        $sql[] = 'SELECT *';
        $sql[] = 'FROM INFORMATION_SCHEMA.COLUMNS as c';

        $this->addTableSchemaWhereConditions($sql, $whitelist);

        $sql[] = 'ORDER BY TABLE_SCHEMA, TABLE_NAME, ORDINAL_POSITION';

        // Run query
        return $this->queryAndFetchAll(implode(' ', $sql));
    }

    /**
     * @param array|InputTable[] $whitelist
     */
    private function queryConstraints(?array $whitelist = null): iterable
    {
        // Build query, REF: https://dev.mysql.com/doc/refman/8.0/en/key-column-usage-table.html
        $sql = [];
        $sql[] = 'SELECT TABLE_SCHEMA, TABLE_NAME, COLUMN_NAME,';
        $sql[] = 'CONSTRAINT_NAME, REFERENCED_TABLE_NAME,';
        $sql[] = 'REFERENCED_COLUMN_NAME, REFERENCED_TABLE_SCHEMA';
        $sql[] = 'FROM INFORMATION_SCHEMA.KEY_COLUMN_USAGE as c';

        $this->addTableSchemaWhereConditions($sql, $whitelist);

        // Run query
        return $this->queryAndFetchAll(implode(' ', $sql));
    }

    private function addTableSchemaWhereConditions(array &$sql, ?array $whitelist): void
    {
        if ($this->database !== null) {
            $sql[] = sprintf(
                'WHERE LOWER(c.TABLE_SCHEMA) = %s',
                $this->connection->quote(mb_strtolower($this->database)),
            );
        } else {
            $sql[] = 'WHERE c.TABLE_SCHEMA NOT IN ("performance_schema", "mysql", "information_schema", "sys")';
        }

        if ($whitelist) {
            $sql[] =sprintf('AND LOWER(c.TABLE_NAME) IN (%s)', $this->quoteTables($whitelist));
        }
    }

    /**
     * @throws \Keboola\DbExtractor\Exception\UserException
     */
    private function queryAndFetchAll(string $sql): iterable
    {
        $result = $this->connection->query($sql);

        try {
            while ($row = $result->fetch()) {
                yield $row;
            }
        } catch (PDOException $e) {
            throw new UserException(sprintf('Cannot load DB metadata: %s', $e->getMessage()));
        }
    }

    private function quoteTables(array $whitelist): string
    {
        return implode(
            ', ',
            array_map(function (InputTable $table) {
                if ($this->database && mb_strtolower($table->getSchema()) !== mb_strtolower($this->database)) {
                    throw new InvalidArgumentException(sprintf(
                        'Table "%s"."%s" is not from used database.',
                        $table->getSchema(),
                        $table->getName(),
                    ));
                }

                return $this->connection->quote(mb_strtolower($table->getName()));
            }, $whitelist),
        );
    }
}
