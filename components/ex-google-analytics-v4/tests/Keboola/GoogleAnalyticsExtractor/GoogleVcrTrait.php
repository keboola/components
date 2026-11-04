<?php

declare(strict_types=1);

namespace Keboola\GoogleAnalyticsExtractor;

use Keboola\VcrTests\VcrTestCaseTrait;

/**
 * Tests that call Google: one cassette per test in tests/cassettes/<Class>/<method>.json (the datadir cases keep
 * theirs in tests/functional/<case>/source/data/cassettes).
 */
trait GoogleVcrTrait
{
    use VcrTestCaseTrait;

    protected function vcrCassetteDirectory(): string
    {
        return dirname(__DIR__, 2) . '/cassettes';
    }
}
