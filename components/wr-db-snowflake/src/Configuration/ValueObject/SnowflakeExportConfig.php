<?php

declare(strict_types=1);

namespace Keboola\DbWriter\Configuration\ValueObject;

use Keboola\DbWriterConfig\Configuration\ValueObject\DatabaseConfig;
use Keboola\DbWriterConfig\Configuration\ValueObject\ExportConfig;
use Keboola\DbWriterConfig\Exception\UserException;

readonly class SnowflakeExportConfig extends ExportConfig
{
    public const TABLE_TYPE_NATIVE = 'native';
    public const TABLE_TYPE_ICEBERG = 'iceberg';

    public static function fromArray(array $config, array $inputMapping, ?DatabaseConfig $databaseConfig = null): self
    {
        $filteredInputMapping = array_filter($inputMapping, fn($v) => $v['source'] === $config['tableId']);
        if (count($filteredInputMapping) === 0) {
            throw new UserException(
                sprintf('Table "%s" in storage input mapping cannot be found.', $config['tableId']),
            );
        }
        $tableFilePath = sprintf(
            '%s/in/tables/%s',
            $config['data_dir'],
            current($filteredInputMapping)['destination'],
        );

        return new self(
            $config['data_dir'],
            $config['writer_class'],
            $databaseConfig ?? DatabaseConfig::fromArray($config['db']),
            $config['tableId'],
            $config['dbName'],
            $config['incremental'] ?? false,
            $config['export'] ?? true,
            !empty($config['primaryKey']) ? $config['primaryKey'] : null,
            array_map(fn($v) => SnowflakeItemConfig::fromArray($v), $config['items']),
            $tableFilePath,
            $config['propagateDescriptions'] ?? true,
            $config['tableType'] ?? self::TABLE_TYPE_NATIVE,
            (string) ($config['icebergExternalVolume'] ?? '') !== '' ? (string) $config['icebergExternalVolume'] : null,
            (string) ($config['icebergBaseLocation'] ?? '') !== '' ? (string) $config['icebergBaseLocation'] : null,
            array_values($config['icebergPartitionBy'] ?? []),
        );
    }

    /**
     * @param string[]|null $primaryKey
     * @param SnowflakeItemConfig[] $items
     * @param string[] $icebergPartitionBy
     */
    public function __construct(
        string $dataDir,
        string $writerClass,
        DatabaseConfig $databaseConfig,
        string $tableId,
        string $dbName,
        bool $incremental,
        bool $export,
        ?array $primaryKey,
        array $items,
        string $tableFilePath,
        bool $propagateDescriptions = true,
        private string $tableType = self::TABLE_TYPE_NATIVE,
        private ?string $icebergExternalVolume = null,
        private ?string $icebergBaseLocation = null,
        private array $icebergPartitionBy = [],
    ) {
        parent::__construct(
            $dataDir,
            $writerClass,
            $databaseConfig,
            $tableId,
            $dbName,
            $incremental,
            $export,
            $primaryKey,
            $items,
            $tableFilePath,
            $propagateDescriptions,
        );
    }

    public function isIceberg(): bool
    {
        return $this->tableType === self::TABLE_TYPE_ICEBERG;
    }

    public function getIcebergExternalVolume(): ?string
    {
        return $this->icebergExternalVolume;
    }

    public function getIcebergBaseLocation(): ?string
    {
        return $this->icebergBaseLocation;
    }

    /**
     * @return string[]
     */
    public function getIcebergPartitionBy(): array
    {
        return $this->icebergPartitionBy;
    }
}
