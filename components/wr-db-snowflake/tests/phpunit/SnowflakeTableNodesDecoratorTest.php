<?php

declare(strict_types=1);

namespace Keboola\DbWriter\Snowflake\Tests;

use Keboola\DbWriter\Configuration\SnowflakeTableNodesDecorator;
use PHPUnit\Framework\TestCase;
use Symfony\Component\Config\Definition\Builder\ArrayNodeDefinition;
use Symfony\Component\Config\Definition\Builder\TreeBuilder;
use Symfony\Component\Config\Definition\Exception\InvalidConfigurationException;
use Symfony\Component\Config\Definition\Processor;

class SnowflakeTableNodesDecoratorTest extends TestCase
{
    public function testTableTypeDefaultsToNative(): void
    {
        $processed = $this->process($this->getRow());

        self::assertSame('native', $processed['tableType']);
        self::assertSame([], $processed['icebergPartitionBy']);
        self::assertArrayNotHasKey('icebergExternalVolume', $processed);
    }

    public function testIcebergRowIsAccepted(): void
    {
        $row = $this->getRow();
        $row['tableType'] = 'iceberg';
        $row['icebergExternalVolume'] = 'my_volume';
        $row['icebergPartitionBy'] = ['DAY("created")'];

        $processed = $this->process($row);

        self::assertSame('iceberg', $processed['tableType']);
        self::assertSame('my_volume', $processed['icebergExternalVolume']);
        self::assertSame(['DAY("created")'], $processed['icebergPartitionBy']);
    }

    public function testUnknownTableTypeIsRejected(): void
    {
        $row = $this->getRow();
        $row['tableType'] = 'external';

        $this->expectException(InvalidConfigurationException::class);
        $this->expectExceptionMessage('tableType');
        $this->process($row);
    }

    /**
     * @param array<string, mixed> $row
     * @return array<string, mixed>
     */
    private function process(array $row): array
    {
        $treeBuilder = new TreeBuilder('row');
        /** @var ArrayNodeDefinition $rootNode */
        $rootNode = $treeBuilder->getRootNode();
        (new SnowflakeTableNodesDecorator())->addNodes($rootNode->children());

        /** @var array<string, mixed> $processed */
        $processed = (new Processor())->process($treeBuilder->buildTree(), [$row]);
        return $processed;
    }

    /**
     * @return array<string, mixed>
     */
    private function getRow(): array
    {
        return [
            'tableId' => 'in.c-main.table',
            'dbName' => 'table',
            'items' => [
                ['name' => 'id', 'dbName' => 'id', 'type' => 'int'],
            ],
        ];
    }
}
