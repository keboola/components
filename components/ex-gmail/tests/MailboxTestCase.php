<?php

namespace Keboola\GmailExtractor;

use Keboola\Csv\CsvFile;
use Keboola\VcrTests\VcrControlClient;
use Keboola\VcrTests\VcrTestCaseTrait;

/**
 * Tests that read the seed emails of tests/vcr-seed.md through the Gmail API.
 *
 * - The recording mailbox is a person's own mailbox. Every query is restricted to the seed label and a seed subject
 *   (seedQuery()), so the extractor never lists or fetches any other mail. Do not add a query without both.
 * - One cassette per test in tests/cassettes/<Class>/<method>.json (recording proxy, keboola/php-vcr-tests).
 * - The values the seed defines (subject, body line, part layout) are asserted in the test code. The values the
 *   mailbox assigns (message and thread ids, Date, sizes) live next to the cassette in tests/fixtures/<Class>/.
 *   Record mode (VCR_MODE=record) writes them from what the mailbox returned; review and commit them together with
 *   the cassette.
 */
abstract class MailboxTestCase extends \PHPUnit_Framework_TestCase
{
    use VcrTestCaseTrait;

    /** Gmail label that holds the seed emails, and nothing else */
    const SEED_LABEL = 'keboola-vcr-test';

    /** Body line of every seed email (tests/vcr-seed.md) */
    const SEED_BODY_LINE = 'VCR seed message for the Gmail extractor tests.';

    /** Headers the tests save: no address header, the cassettes redact those */
    const SEED_HEADERS = ['Subject', 'Date'];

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
     * Gmail search for exactly one seed email: its label and its subject as a phrase.
     */
    protected function seedQuery(string $subject): string
    {
        return sprintf('label:%s subject:"%s"', self::SEED_LABEL, $subject);
    }

    protected function createGmailService(): \Google_Service_Gmail
    {
        $client = new \Google_Client;
        $client->setApplicationName('Keboola Gmail Extractor (dev)');
        $client->setScopes(\Google_Service_Gmail::GMAIL_READONLY);
        $client->setClientId(getenv('ENV_GMAIL_EXTRACTOR_APP_KEY'));
        $client->setClientSecret(getenv('ENV_GMAIL_EXTRACTOR_APP_SECRET'));
        $client->setAccessType('offline');
        $client->setAccessToken(getenv('ENV_GMAIL_EXTRACTOR_ACCESS_TOKEN_JSON'));
        if ($client->isAccessTokenExpired()) {
            $client->refreshToken($client->getRefreshToken());
        }
        return new \Google_Service_Gmail($client);
    }

    /**
     * Checks the output against what the seed email defines: one message, its Subject, a Date, and a text/plain and a
     * text/html part that both carry the seed body line. $nested: the text parts sit inside a nested multipart (the
     * seed has an attachment), so their part ids are "<n>.<m>".
     */
    protected function assertSeedOutput(OutputFiles $outputFiles, string $query, string $subject, bool $nested)
    {
        $messages = $this->readCsv($outputFiles->getMessagesFile());
        $this->assertCount(1, $messages, 'The query must find exactly one seed email (tests/vcr-seed.md).');
        $messageId = $messages[0]['id'];

        $this->assertEquals(
            [['query' => $query, 'messageId' => $messageId]],
            $this->readCsv($outputFiles->getQueriesFile())
        );

        $headers = [];
        foreach ($this->readCsv($outputFiles->getHeadersFile()) as $row) {
            $this->assertEquals($messageId, $row['messageId']);
            $headers[$row['name']] = $row['value'];
        }
        ksort($headers);
        $this->assertEquals(['Date', 'Subject'], array_keys($headers));
        $this->assertEquals($subject, $headers['Subject']);

        $partsByMimeType = [];
        foreach ($this->readCsv($outputFiles->getPartsFile()) as $part) {
            $this->assertEquals($messageId, $part['messageId']);
            $partsByMimeType[$part['mimeType']][] = $part;
        }
        ksort($partsByMimeType);
        $this->assertEquals(['text/html', 'text/plain'], array_keys($partsByMimeType), 'Text parts of the seed email');
        foreach ($partsByMimeType as $mimeType => $parts) {
            $this->assertCount(1, $parts, $mimeType . ' parts (an attachment has no inline data)');
            $this->assertContains(self::SEED_BODY_LINE, $parts[0]['bodyData'], $mimeType . ' body');
            $this->assertEquals(
                $nested ? 1 : 0,
                preg_match('/^\d+\.\d+$/', $parts[0]['partId']),
                sprintf('%s part id "%s" (nested: %s)', $mimeType, $parts[0]['partId'], $nested ? 'yes' : 'no')
            );
        }
    }

    /**
     * Compares each output file with its expected copy in tests/fixtures/<Class>/. Record mode writes the copy first.
     * No output file may hold an email address: the seed emails have none (send them without a signature).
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
            $this->assertNotRegExp(
                '/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/',
                $actual,
                $fileName . ' holds an email address'
            );
            $expectedFile = $fixturePath . '/' . $fileName;
            if ($record) {
                file_put_contents($expectedFile, $actual);
            }
            $this->assertFileExists(
                $expectedFile,
                'No expected output for the seed emails yet: record the test (VCR_MODE=record) and commit '
                . 'tests/fixtures with the cassette.'
            );
            $this->assertEquals(file_get_contents($expectedFile), $actual, $fileName);
        }
    }

    /**
     * @return array[] rows keyed by the header row
     */
    private function readCsv(CsvFile $file): array
    {
        $csv = new CsvFile($file->getPathname());
        $rows = [];
        $columns = null;
        foreach ($csv as $row) {
            if ($columns === null) {
                $columns = $row;
                continue;
            }
            $rows[] = array_combine($columns, $row);
        }
        return $rows;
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
