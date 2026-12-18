<?php

declare(strict_types=1);

namespace Keboola\DbWriter\Snowflake\Tests;

use Keboola\DbWriter\Configuration\ValueObject\SnowflakeExportConfig;
use PHPUnit\Framework\TestCase;

class SnowflakeExportConfigTest extends TestCase
{
    public function testPropagateDescriptionsDefaultsToTrue(): void
    {
        $exportConfig = SnowflakeExportConfig::fromArray($this->getConfig(), $this->getInputMapping());

        self::assertTrue($exportConfig->shouldPropagateDescriptions());
    }

    public function testPropagateDescriptionsFalseIsPassedThrough(): void
    {
        $config = $this->getConfig();
        $config['propagateDescriptions'] = false;

        $exportConfig = SnowflakeExportConfig::fromArray($config, $this->getInputMapping());

        self::assertFalse($exportConfig->shouldPropagateDescriptions());
    }

    public function testTableTypeDefaultsToNative(): void
    {
        $exportConfig = SnowflakeExportConfig::fromArray($this->getConfig(), $this->getInputMapping());

        self::assertFalse($exportConfig->isIceberg());
        self::assertNull($exportConfig->getIcebergExternalVolume());
        self::assertNull($exportConfig->getIcebergBaseLocation());
        self::assertSame([], $exportConfig->getIcebergPartitionBy());
    }

    public function testIcebergOptionsArePassedThrough(): void
    {
        $config = $this->getConfig();
        $config['tableType'] = 'iceberg';
        $config['icebergExternalVolume'] = 'my_volume';
        $config['icebergBaseLocation'] = 'my/path';
        $config['icebergPartitionBy'] = ['DAY("created")'];

        $exportConfig = SnowflakeExportConfig::fromArray($config, $this->getInputMapping());

        self::assertTrue($exportConfig->isIceberg());
        self::assertSame('my_volume', $exportConfig->getIcebergExternalVolume());
        self::assertSame('my/path', $exportConfig->getIcebergBaseLocation());
        self::assertSame(['DAY("created")'], $exportConfig->getIcebergPartitionBy());
        self::assertFalse($exportConfig->isIncremental());
    }

    public function testIcebergBaseLocationZeroIsKept(): void
    {
        $config = $this->getConfig();
        $config['tableType'] = 'iceberg';
        $config['icebergBaseLocation'] = '0';

        $exportConfig = SnowflakeExportConfig::fromArray($config, $this->getInputMapping());

        self::assertSame('0', $exportConfig->getIcebergBaseLocation());
    }

    /**
     * @return array<string, mixed>
     */
    private function getConfig(): array
    {
        return [
            'data_dir' => '/data',
            'writer_class' => 'Snowflake',
            'db' => [
                'host' => 'host',
                'database' => 'database',
                'user' => 'user',
                '#password' => 'password',
                'schema' => 'schema',
            ],
            'tableId' => 'in.c-main.table',
            'dbName' => 'table',
            'items' => [
                ['name' => 'id', 'dbName' => 'id', 'type' => 'int', 'size' => '', 'nullable' => false],
            ],
        ];
    }

    /**
     * @return array<int, array<string, mixed>>
     */
    private function getInputMapping(): array
    {
        return [['source' => 'in.c-main.table', 'destination' => 'table.csv', 'columns' => ['id']]];
    }
}
