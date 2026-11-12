<?php

declare(strict_types=1);

namespace MongoExtractor\Tests\Unit;

use DateTimeImmutable;
use Generator;
use Keboola\Component\UserException;
use MongoExtractor\Config\ExportOptions;
use MongoExtractor\Export;
use MongoExtractor\IncrementalFetchingLookback;
use PHPUnit\Framework\TestCase;
use Psr\Log\AbstractLogger;
use Stringable;

class IncrementalFetchingLookbackTest extends TestCase
{
    /**
     * @dataProvider dateLookbackProvider
     */
    public function testDateBoundIsBeforeWatermark(string $lookback, string $watermark, string $expectedBound): void
    {
        $bound = IncrementalFetchingLookback::lowerBound(sprintf('ISODate("%s")', $watermark), $lookback);

        self::assertSame(sprintf('ISODate("%s")', $expectedBound), $bound);
        self::assertLessThanOrEqual(new DateTimeImmutable($watermark), new DateTimeImmutable($expectedBound));
    }

    /**
     * @return Generator<string, array{string, string, string}>
     */
    public function dateLookbackProvider(): Generator
    {
        yield 'bare duration' => ['20 minutes', '2026-11-03T14:37:42.526Z', '2026-11-03T14:17:42.526Z'];
        yield 'trailing ago' => ['20 minutes ago', '2026-11-03T14:37:42.526Z', '2026-11-03T14:17:42.526Z'];
        yield 'leading minus' => ['-20 minutes', '2026-11-03T14:37:42.526Z', '2026-11-03T14:17:42.526Z'];
        yield 'sign and space' => ['- 20 minutes', '2026-11-03T14:37:42.526Z', '2026-11-03T14:17:42.526Z'];
        yield 'leading plus' => ['+2 days', '2026-11-03T14:37:42.526Z', '2026-11-01T14:37:42.526Z'];
        yield 'combined units' => ['1 hour 30 minutes', '2026-11-03T14:37:42.526Z', '2026-11-03T13:07:42.526Z'];
        yield 'combined with and' => ['1 hour and 30 minutes', '2026-11-03T14:37:42.526Z', '2026-11-03T13:07:42.526Z'];
        yield 'zero seconds' => ['0 seconds', '2026-11-03T14:37:42.526Z', '2026-11-03T14:37:42.526Z'];
        yield 'seconds' => ['300 seconds', '2026-11-03T14:37:42.526Z', '2026-11-03T14:32:42.526Z'];
        yield 'week, case and spaces' => ['  1 Week  ', '2026-11-03T14:37:42.526Z', '2026-10-27T14:37:42.526Z'];
        yield 'across midnight' => ['5 minutes', '2026-11-03T00:02:00.000Z', '2026-11-02T23:57:00.000Z'];
        yield 'across new year' => ['1 day', '2026-01-01T00:00:00Z', '2025-12-31T00:00:00.000Z'];
        yield 'without milliseconds' => ['1 minute', '2026-11-03T14:37:42Z', '2026-11-03T14:36:42.000Z'];
        yield 'offset timezone in state' => [
            '1 minute',
            '2026-11-03T15:37:42.526+01:00',
            '2026-11-03T14:36:42.526Z',
        ];
    }

    /**
     * @dataProvider invalidDurationProvider
     */
    public function testInvalidDurationForDateColumnFails(string|int|float $lookback, string $expectedMessage): void
    {
        $this->expectException(UserException::class);
        $this->expectExceptionMessage($expectedMessage);

        IncrementalFetchingLookback::lowerBound('ISODate("2026-11-03T14:37:42.526Z")', $lookback);
    }

    /**
     * @return Generator<string, array{string|int|float, string}>
     */
    public function invalidDurationProvider(): Generator
    {
        $notDuration = 'is not a duration. Use a number with a unit';
        $notNumber = 'for a date column must be a duration, e.g. "300 seconds", "5 minutes"';
        yield 'garbage' => ['abc', '"abc" ' . $notDuration];
        yield 'absolute date' => ['2026-01-01', '"2026-01-01" ' . $notDuration];
        yield 'relative day name' => ['next monday', '"next monday" ' . $notDuration];
        yield 'yesterday' => ['yesterday', '"yesterday" ' . $notDuration];
        yield 'unknown unit' => ['2 months', '"2 months" ' . $notDuration];
        yield 'missing unit' => ['5 minutes 10', '"5 minutes 10" ' . $notDuration];
        yield 'integer' => [300, $notNumber];
        yield 'float' => [1.5, $notNumber];
        yield 'numeric string' => ['300', $notNumber];
    }

    /**
     * @dataProvider numericLookbackProvider
     */
    public function testNumericBoundIsBeforeWatermark(
        string|int|float $watermark,
        string|int|float $lookback,
        string|int|float $expectedBound,
    ): void {
        self::assertSame($expectedBound, IncrementalFetchingLookback::lowerBound($watermark, $lookback));
    }

    /**
     * @return Generator<string, array{string|int|float, string|int|float, string|int|float}>
     */
    public function numericLookbackProvider(): Generator
    {
        yield 'integer' => [1000, 100, 900];
        yield 'integer, numeric string' => [1000, '100', 900];
        yield 'integer, negative string' => [1000, '-100', 900];
        yield 'integer, negative number' => [1000, -100, 900];
        yield 'integer, plus string' => [1000, '+100', 900];
        yield 'integer, zero' => [1000, 0, 1000];
        yield 'integer, below zero' => [50, 100, -50];
        yield 'integer, fractional lookback rounds down' => [1000, 0.5, 999];
        yield 'long integer' => [2090845886852, 86400000, 2090759486852];
        yield 'float' => [783.5, 0.25, 783.25];
        yield 'float, integer lookback' => [783.5, 3, 780.5];
        yield 'decimal' => ['NumberDecimal("783.028")', '762.778', 'NumberDecimal("20.250")'];
        yield 'decimal, keeps precision' => [
            'NumberDecimal("12345678901234567890.123456789")',
            '0.000000001',
            'NumberDecimal("12345678901234567890.123456788")',
        ];
        yield 'decimal, keeps trailing zeros' => ['NumberDecimal("10.50")', 1, 'NumberDecimal("9.50")'];
        yield 'decimal, borrow across the point' => ['NumberDecimal("10")', '0.001', 'NumberDecimal("9.999")'];
        yield 'decimal, below zero' => ['NumberDecimal("1.5")', '2.25', 'NumberDecimal("-0.75")'];
        yield 'decimal, negative watermark' => ['NumberDecimal("-1.5")', '2', 'NumberDecimal("-3.5")'];
        yield 'decimal, to exactly zero' => ['NumberDecimal("2.5")', '2.5', 'NumberDecimal("0.0")'];
        yield 'decimal, exponent' => ['NumberDecimal("1.23E+5")', '3', 'NumberDecimal("122997")'];
        yield 'decimal, negative exponent' => ['NumberDecimal("1E-7")', '0', 'NumberDecimal("0.0000001")'];
        yield 'decimal, signed string' => ['NumberDecimal("783.028")', '-0.028', 'NumberDecimal("783.000")'];
        yield 'decimal, float lookback' => ['NumberDecimal("783.028")', 0.5, 'NumberDecimal("782.528")'];
    }

    /**
     * @dataProvider invalidNumberProvider
     */
    public function testInvalidNumberForNumericColumnFails(string|int|float $watermark, string $lookback): void
    {
        $this->expectException(UserException::class);
        $this->expectExceptionMessage('for a numeric column must be a number, e.g. 100 or "0.5", not "'
            . $lookback . '"');

        IncrementalFetchingLookback::lowerBound($watermark, $lookback);
    }

    /**
     * @return Generator<string, array{string|int|float, string}>
     */
    public function invalidNumberProvider(): Generator
    {
        yield 'duration for integer' => [1000, '5 minutes'];
        yield 'duration for float' => [12.5, '5 minutes'];
        yield 'duration for decimal' => ['NumberDecimal("783.028")', '5 minutes'];
        yield 'garbage for integer' => [1000, 'abc'];
        yield 'exponent string' => [1000, '1e3'];
    }

    /**
     * @dataProvider unsupportedWatermarkProvider
     */
    public function testUnsupportedColumnTypeFails(string $watermark): void
    {
        $this->expectException(UserException::class);
        $this->expectExceptionMessage(
            'The "incrementalFetchingLookback" supports only date and numeric incremental fetching columns.',
        );

        IncrementalFetchingLookback::lowerBound($watermark, '5 minutes');
    }

    /**
     * @return Generator<string, array{string}>
     */
    public function unsupportedWatermarkProvider(): Generator
    {
        yield 'object id' => ['ObjectId("5716054bee6e764c94fa7ddd")'];
        yield 'string' => ['abc'];
        yield 'numeric string' => ['123'];
    }

    public function testDecimalNotANumberFails(): void
    {
        $this->expectException(UserException::class);
        $this->expectExceptionMessage('cannot be applied to the last fetched value "NaN"');

        IncrementalFetchingLookback::lowerBound('NumberDecimal("NaN")', 1);
    }

    /**
     * @dataProvider buildParamsProvider
     */
    public function testBuildIncrementalFetchingParams(
        string|int|null $lookback,
        string|int|float|null $inputState,
        string $expectedQuery,
    ): void {
        $exportOptions = Export::buildIncrementalFetchingParams($this->createExportOptions($lookback), $inputState);

        self::assertSame($expectedQuery, $exportOptions->getQuery());
        self::assertSame('{"finishedAt":1}', $exportOptions->getSort());
    }

    /**
     * @return Generator<string, array{string|int|null, string|int|float|null, string}>
     */
    public function buildParamsProvider(): Generator
    {
        yield 'date lookback' => [
            '5 minutes',
            'ISODate("2026-11-03T14:37:42.526Z")',
            '{"finishedAt":{"$gte":{"$date": "2026-11-03T14:32:42.526Z"}}}',
        ];
        yield 'integer lookback' => [100, 1000, '{"finishedAt":{"$gte":900}}'];
        yield 'decimal lookback' => [
            '0.5',
            'NumberDecimal("10.50")',
            '{"finishedAt":{"$gte":{"$numberDecimal": "10.00"}}}',
        ];
        yield 'no lookback keeps the stored date' => [
            null,
            'ISODate("2026-11-03T14:37:42.526Z")',
            '{"finishedAt":{"$gte":{"$date": "2026-11-03T14:37:42.526Z"}}}',
        ];
        yield 'empty lookback keeps the stored date' => [
            '',
            'ISODate("2026-11-03T14:37:42.526Z")',
            '{"finishedAt":{"$gte":{"$date": "2026-11-03T14:37:42.526Z"}}}',
        ];
        yield 'no lookback keeps object id' => [
            null,
            'ObjectId("5716054bee6e764c94fa7ddd")',
            '{"finishedAt":{"$gte":{"$oid": "5716054bee6e764c94fa7ddd"}}}',
        ];
        yield 'first run without state ignores lookback' => ['5 minutes', null, '{}'];
    }

    public function testBuildIncrementalFetchingParamsLogsTheBound(): void
    {
        $logger = new class extends AbstractLogger {
            /** @var string[] */
            public array $messages = [];

            /**
             * @param mixed[] $context
             */
            public function log(mixed $level, string|Stringable $message, array $context = []): void
            {
                $this->messages[] = (string) $message;
            }
        };
        Export::buildIncrementalFetchingParams(
            $this->createExportOptions('5 minutes'),
            'ISODate("2026-11-03T14:37:42.526Z")',
            $logger,
        );

        self::assertSame(
            [
                'Incremental fetching lookback "5 minutes": fetching from ISODate("2026-11-03T14:32:42.526Z"), '
                . 'the last fetched value is ISODate("2026-11-03T14:37:42.526Z").',
            ],
            $logger->messages,
        );
    }

    private function createExportOptions(string|int|null $lookback): ExportOptions
    {
        $options = [
            'tableName' => 'runs',
            'collection' => 'runs',
            'mode' => ExportOptions::MODE_RAW,
            'incremental' => true,
            'incrementalFetchingColumn' => 'finishedAt',
        ];
        if ($lookback !== null) {
            $options['incrementalFetchingLookback'] = $lookback;
        }

        return new ExportOptions($options);
    }
}
