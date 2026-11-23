<?php

declare(strict_types=1);

namespace MongoExtractor;

use DateInterval;
use DateTimeImmutable;
use DateTimeZone;
use Keboola\Component\UserException;
use Throwable;

/**
 * Lowers the stored incremental fetching value (the watermark) by "incrementalFetchingLookback".
 *
 * The lookback is a magnitude that is always subtracted from the watermark, never a parsed point in
 * time: "20 minutes", "20 minutes ago", "-20 minutes" and "+20 minutes" all move the lower bound 20
 * minutes back. Feeding a relative string to strtotime() would turn "20 minutes ago" or "-20 minutes"
 * into a bound AFTER the watermark and silently skip documents.
 */
class IncrementalFetchingLookback
{
    public const OPTION = 'incrementalFetchingLookback';

    private const DURATION_UNITS = [
        'sec' => 1,
        'secs' => 1,
        'second' => 1,
        'seconds' => 1,
        'min' => 60,
        'mins' => 60,
        'minute' => 60,
        'minutes' => 60,
        'hour' => 3600,
        'hours' => 3600,
        'day' => 86400,
        'days' => 86400,
        'week' => 604800,
        'weeks' => 604800,
    ];

    private const DURATION_PART = '\d+\s*[a-z]+';

    /**
     * @throws \Keboola\Component\UserException
     */
    public static function lowerBound(string|int|float $watermark, string|int|float $lookback): string|int|float
    {
        if (is_string($watermark) && preg_match('~^ISODate\("(.+)"\)$~', $watermark, $m)) {
            return sprintf('ISODate("%s")', self::dateBound($m[1], $lookback));
        }

        if (is_string($watermark) && preg_match('~^NumberDecimal\("(.+)"\)$~', $watermark, $m)) {
            return sprintf('NumberDecimal("%s")', self::decimalBound($m[1], self::numericMagnitude($lookback)));
        }

        if (is_int($watermark)) {
            $magnitude = self::numericMagnitude($lookback);
            if (preg_match('~^\d+$~', $magnitude)) {
                return $watermark - (int) $magnitude;
            }
            // A fractional lookback on an integer column: round the bound down, so it stays an
            // integer and still covers the whole lookback.
            return (int) floor($watermark - (float) $magnitude);
        }

        if (is_float($watermark)) {
            return $watermark - (float) self::numericMagnitude($lookback);
        }

        throw new UserException(sprintf(
            'The "%s" supports only date and numeric incremental fetching columns. '
            . 'Remove it, or use a date or numeric column in "incrementalFetchingColumn".',
            self::OPTION,
        ));
    }

    /**
     * Parses a bare duration ("20 minutes", "1 hour 30 minutes", "2 days") into seconds.
     * A leading sign and a trailing "ago" are ignored, so only the magnitude is used.
     *
     * @throws \Keboola\Component\UserException
     */
    public static function durationToSeconds(string $duration): int
    {
        $normalized = strtolower(trim($duration));
        $normalized = trim(ltrim($normalized, '+-'));
        $normalized = trim((string) preg_replace('~\s+ago$~', '', $normalized));

        $pattern = sprintf(
            '~^%1$s(?:(?:\s*,\s*|\s+and\s+|\s+)%1$s)*$~',
            self::DURATION_PART,
        );
        if (!preg_match($pattern, $normalized)) {
            throw self::invalidDuration($duration);
        }

        preg_match_all('~(\d+)\s*([a-z]+)~', $normalized, $parts, PREG_SET_ORDER);
        $seconds = 0;
        foreach ($parts as [, $amount, $unit]) {
            if (!isset(self::DURATION_UNITS[$unit]) || strlen(ltrim($amount, '0')) > 12) {
                throw self::invalidDuration($duration);
            }
            $seconds += (int) $amount * self::DURATION_UNITS[$unit];
        }

        return $seconds;
    }

    /**
     * @throws \Keboola\Component\UserException
     */
    private static function dateBound(string $isoDate, string|int|float $lookback): string
    {
        if (!is_string($lookback) || is_numeric(trim($lookback))) {
            throw new UserException(sprintf(
                'The "%s" for a date column must be a duration, e.g. "300 seconds", "5 minutes" '
                . 'or "1 hour 30 minutes", not a number.',
                self::OPTION,
            ));
        }

        $seconds = self::durationToSeconds($lookback);
        try {
            $date = new DateTimeImmutable($isoDate);
        } catch (Throwable $e) {
            throw new UserException(sprintf('Cannot read the last fetched date "%s".', $isoDate), 0, $e);
        }

        return $date
            ->setTimezone(new DateTimeZone('UTC'))
            ->sub(new DateInterval(sprintf('PT%dS', $seconds)))
            ->format('Y-m-d\TH:i:s.v\Z');
    }

    /**
     * Returns the lookback for a numeric column as an unsigned decimal string.
     *
     * @throws \Keboola\Component\UserException
     */
    private static function numericMagnitude(string|int|float $lookback): string
    {
        if (is_int($lookback)) {
            return sprintf('%d', abs($lookback));
        }
        if (is_float($lookback)) {
            return ltrim(self::floatToDecimal($lookback), '-');
        }

        $magnitude = trim(ltrim(trim($lookback), '+-'));
        if (!preg_match('~^(?:\d+(?:\.\d+)?|\.\d+)$~', $magnitude)) {
            throw new UserException(sprintf(
                'The "%s" for a numeric column must be a number, e.g. 100 or "0.5", not "%s".',
                self::OPTION,
                $lookback,
            ));
        }

        return $magnitude;
    }

    private static function floatToDecimal(float $value): string
    {
        $string = json_encode($value) ?: '0';
        if (!preg_match('~[eE]~', $string)) {
            return $string;
        }

        return rtrim(rtrim(sprintf('%.20F', $value), '0'), '.');
    }

    /**
     * Exact subtraction of an unsigned decimal string from a Decimal128 string, without floats,
     * so the bound keeps the precision of the stored value.
     *
     * @throws \Keboola\Component\UserException
     */
    private static function decimalBound(string $decimal, string $magnitude): string
    {
        [$watermarkNegative, $watermarkDigits, $watermarkScale] = self::parseDecimal($decimal);
        [, $lookbackDigits, $lookbackScale] = self::parseDecimal($magnitude);

        $scale = max($watermarkScale, $lookbackScale);
        $a = $watermarkDigits . str_repeat('0', $scale - $watermarkScale);
        $b = $lookbackDigits . str_repeat('0', $scale - $lookbackScale);

        if ($watermarkNegative) {
            $negative = true;
            $digits = self::addDigits($a, $b);
        } elseif (self::compareDigits($a, $b) >= 0) {
            $negative = false;
            $digits = self::subtractDigits($a, $b);
        } else {
            $negative = true;
            $digits = self::subtractDigits($b, $a);
        }

        $digits = str_pad($digits, $scale + 1, '0', STR_PAD_LEFT);
        $result = $scale > 0
            ? substr($digits, 0, -$scale) . '.' . substr($digits, -$scale)
            : $digits;
        if ($negative && trim($digits, '0') !== '') {
            $result = '-' . $result;
        }

        return $result;
    }

    /**
     * @return array{bool, string, int} sign, digits without a decimal point, number of fraction digits
     * @throws \Keboola\Component\UserException
     */
    private static function parseDecimal(string $value): array
    {
        if (!preg_match('~^([+-]?)(\d*)(?:\.(\d*))?(?:[eE]([+-]?\d+))?$~', $value, $m)
            || ($m[2] === '' && ($m[3] ?? '') === '')
        ) {
            throw new UserException(sprintf(
                'The "%s" cannot be applied to the last fetched value "%s".',
                self::OPTION,
                $value,
            ));
        }

        $fraction = $m[3] ?? '';
        $digits = $m[2] . $fraction;
        $scale = strlen($fraction) - (int) ($m[4] ?? 0);
        if ($scale < 0) {
            $digits .= str_repeat('0', -$scale);
            $scale = 0;
        }
        $digits = ltrim($digits, '0');

        return [$m[1] === '-', $digits === '' ? '0' : $digits, $scale];
    }

    private static function compareDigits(string $a, string $b): int
    {
        $a = ltrim($a, '0');
        $b = ltrim($b, '0');
        if (strlen($a) !== strlen($b)) {
            return strlen($a) <=> strlen($b);
        }

        return strcmp($a, $b) <=> 0;
    }

    private static function addDigits(string $a, string $b): string
    {
        $length = max(strlen($a), strlen($b));
        $a = str_pad($a, $length, '0', STR_PAD_LEFT);
        $b = str_pad($b, $length, '0', STR_PAD_LEFT);
        $result = '';
        $carry = 0;
        for ($i = $length - 1; $i >= 0; $i--) {
            $sum = (int) $a[$i] + (int) $b[$i] + $carry;
            $result = ($sum % 10) . $result;
            $carry = intdiv($sum, 10);
        }

        return ltrim(($carry > 0 ? (string) $carry : '') . $result, '0') ?: '0';
    }

    /**
     * Subtracts $b from $a, where $a >= $b.
     */
    private static function subtractDigits(string $a, string $b): string
    {
        $length = max(strlen($a), strlen($b));
        $a = str_pad($a, $length, '0', STR_PAD_LEFT);
        $b = str_pad($b, $length, '0', STR_PAD_LEFT);
        $result = '';
        $borrow = 0;
        for ($i = $length - 1; $i >= 0; $i--) {
            $difference = (int) $a[$i] - (int) $b[$i] - $borrow;
            $borrow = $difference < 0 ? 1 : 0;
            $result = ($difference + 10 * $borrow) . $result;
        }

        return ltrim($result, '0') ?: '0';
    }

    private static function invalidDuration(string $duration): UserException
    {
        return new UserException(sprintf(
            'The "%s" value "%s" is not a duration. Use a number with a unit (seconds, minutes, hours, '
            . 'days or weeks), e.g. "300 seconds", "5 minutes" or "1 hour 30 minutes".',
            self::OPTION,
            $duration,
        ));
    }
}
