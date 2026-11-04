<?php

namespace Keboola\GmailExtractor;

use Keboola\VcrTests\VcrControlClient;
use Keboola\VcrTests\VcrTestCaseTrait;

/**
 * Tests that read the test mailbox through the Gmail API.
 *
 * - One cassette per test in tests/cassettes/<Class>/<method>.json (recording proxy, keboola/php-vcr-tests).
 * - The expected output (message and thread ids, the To, Subject and Date headers, the text parts) belongs to the
 *   mailbox the cassette was recorded from, so it lives next to the cassette in tests/fixtures/<Class>/ and not in
 *   the test code. Record mode (VCR_MODE=record) writes it from what the mailbox returned; review and commit it
 *   together with the cassette.
 */
abstract class MailboxTestCase extends \PHPUnit_Framework_TestCase
{
    use VcrTestCaseTrait;

    protected function vcrCassetteDirectory(): string
    {
        return __DIR__ . '/cassettes';
    }

    /**
     * PHPUnit 5.7 has no dataName(), which the trait's version calls. These tests have no data sets.
     */
    protected function vcrCassettePathForTest(): string
    {
        return sprintf('%s/%s/%s.json', $this->vcrCassetteDirectory(), $this->shortClassName(), $this->getName(false));
    }

    /**
     * Compares each output file with its expected copy in tests/fixtures/<Class>/. Record mode writes the copy first.
     */
    protected function assertOutputMatchesFixtures(string $outputPath, array $fileNames)
    {
        $fixturePath = sprintf('%s/fixtures/%s', __DIR__, $this->shortClassName());
        $record = VcrControlClient::mode() === 'record';
        if ($record && !is_dir($fixturePath)) {
            mkdir($fixturePath, 0755, true);
        }

        foreach ($fileNames as $fileName) {
            $this->assertFileExists($outputPath . '/' . $fileName);
            $actual = $this->normalizeNewlines(file_get_contents($outputPath . '/' . $fileName));
            $expectedFile = $fixturePath . '/' . $fileName;
            if ($record) {
                file_put_contents($expectedFile, $actual);
            }
            $this->assertFileExists(
                $expectedFile,
                'No expected output for the test mailbox yet: record the test (VCR_MODE=record) and commit '
                . 'tests/fixtures with the cassette.'
            );
            $this->assertEquals(file_get_contents($expectedFile), $actual, $fileName);
        }
    }

    /**
     * Replaces all non-standard newlines with "\n"
     * @param string $string
     * @return string
     */
    private function normalizeNewlines($string)
    {
        return str_replace(["\r\n", "\r"], "\n", $string);
    }

    private function shortClassName(): string
    {
        return (new \ReflectionClass(static::class))->getShortName();
    }
}
