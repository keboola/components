<?php

declare(strict_types=1);

namespace Keboola\GoogleSheetsWriter;

use Keboola\GoogleSheetsWriter\Test\BaseTest;
use Keboola\VcrTests\VcrControlClient;
use Keboola\VcrTests\VcrTestCaseTrait;

/**
 * Tests that call Google Drive and Sheets: one cassette per test in tests/cassettes/<Class>/<method>.json, including
 * the clean-up in setUp() and the files each test creates.
 */
abstract class VcrTestCase extends BaseTest
{
    use VcrTestCaseTrait;

    protected function vcrCassetteDirectory(): string
    {
        return dirname(__DIR__, 2) . '/cassettes';
    }

    protected function isBehindVcrProxy(): bool
    {
        return VcrControlClient::fromEnvironment() !== null;
    }

    /**
     * Fewer rows when the traffic is recorded or replayed, so the cassette stays small enough to commit.
     * The long table (12,000 rows) still spans three 5,000-line pages of the writer, the last one partial, so it
     * covers paging. The wide table (1,000 rows, 41 columns) fits in one page; it covers the two-letter end column.
     */
    protected function rowCount(int $live, int $behindVcrProxy): int
    {
        return $this->isBehindVcrProxy() ? $behindVcrProxy : $live;
    }

    /**
     * A fixed pseudo-random cell value: the same on every run, so a replayed request body matches the recording.
     * It starts with a letter, so Sheets never reads it as a number.
     */
    protected static function cellValue(int $row, int $column = 0): string
    {
        return 'v' . substr(md5($row . '-' . $column), 0, 12);
    }
}
