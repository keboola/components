<?php

declare(strict_types=1);

namespace Keboola\TelemetryData\Tests;

use Keboola\TelemetryData\TableDescriptions;
use PHPUnit\Framework\Assert;
use PHPUnit\Framework\TestCase;

class TableDescriptionsTest extends TestCase
{
    public function testActiveTableHasDescriptions(): void
    {
        Assert::assertSame(
            'This table shows main and development [branches](https://help.keboola.com/components/branches/) '
            . 'in the project.',
            TableDescriptions::getTableDescription('kbc_branch'),
        );
        Assert::assertSame(
            TableDescriptions::getTableDescription('kbc_branch'),
            TableDescriptions::getTableDescription('KBC_BRANCH'),
        );
        Assert::assertSame(
            'Name of the branch',
            TableDescriptions::getColumnDescription('KBC_BRANCH', 'KBC_BRANCH'),
        );
    }

    public function testDeprecatedOrUnknownTableHasNoDescriptions(): void
    {
        Assert::assertNull(TableDescriptions::getTableDescription('kbc_workspace'));
        Assert::assertNull(TableDescriptions::getColumnDescription('kbc_workspace', 'kbc_workspace_id'));
        Assert::assertNull(TableDescriptions::getTableDescription('unknown_table'));
        Assert::assertNull(TableDescriptions::getColumnDescription('kbc_branch', 'dst_timestamp'));
    }
}
