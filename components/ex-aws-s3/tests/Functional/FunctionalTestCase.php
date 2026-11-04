<?php

declare(strict_types=1);

namespace Keboola\S3ExtractorTest\Functional;

use Aws\S3\S3Client;
use Keboola\Component\JsonHelper;
use Keboola\DatadirTests\AbstractDatadirTestCase;
use Keboola\DatadirTests\DatadirTestSpecificationInterface;
use Keboola\Temp\Temp;
use Keboola\VcrTests\VcrControlClient;
use Keboola\VcrTests\VcrDatadirTestTrait;
use RuntimeException;
use Symfony\Component\Process\Process;

class FunctionalTestCase extends AbstractDatadirTestCase
{
    // Through the recording proxy (keboola.vcr, tests/vcr.json) each test replays its own cassette. Several tests
    // and data sets share one case directory, so a cassette is named after the test: <source>/cassettes/<test>.json
    use VcrDatadirTestTrait;

    // LastModified values the tests read from S3 in-process (outside a cassette), written when recording
    private const LAST_MODIFIED_SNAPSHOT = __DIR__ . '/vcr-last-modified.json';

    protected const AWS_S3_BUCKET_ENV = 'AWS_S3_BUCKET';
    protected const ACCOUNT_ID_ENV = 'ACCOUNT_ID';
    protected const ROLE_NAME_ENV = 'ROLE_NAME';
    protected const AWS_S3_ACCESS_KEY_ENV = 'DOWNLOAD_USER_AWS_ACCESS_KEY';
    protected const AWS_S3_SECRET_KEY_ENV = 'DOWNLOAD_USER_AWS_SECRET_KEY';
    protected const UPDATE_AWS_S3_ACCESS_KEY_ENV = 'UPLOAD_USER_AWS_ACCESS_KEY';
    protected const UPDATE_AWS_S3_SECRET_KEY_ENV = 'UPLOAD_USER_AWS_SECRET_KEY';
    protected const UPDATE_AWS_S3_BUCKET = 'AWS_S3_BUCKET';
    protected const UPDATE_AWS_REGION = 'AWS_REGION';

    private static string $testId = '';

    private static int $lastModifiedCalls = 0;

    protected function setUp(): void
    {
        parent::setUp();
        self::$testId = (new \ReflectionClass($this))->getShortName() . '::' . $this->getName();
        self::$lastModifiedCalls = 0;
    }

    protected function getTempDatadir(DatadirTestSpecificationInterface $specification): Temp
    {
        $source = $specification->getSourceDatadirDirectory();
        if ($source !== null) {
            $this->startVcrCase($source);
        }
        return parent::getTempDatadir($specification);
    }

    /**
     * Starts this test's cassette; for tests that call S3 in-process without a datadir.
     */
    protected function startVcrCase(string $sourceDatadirDirectory): void
    {
        $this->vcrClient = VcrControlClient::fromEnvironment();
        if ($this->vcrClient === null) {
            return;
        }
        $name = $this->getName(false);
        if ($this->usesDataProvider()) {
            $name .= '-' . preg_replace('/[^A-Za-z0-9_.-]+/', '-', (string) $this->dataName());
        }
        $directory = realpath($sourceDatadirDirectory) ?: $sourceDatadirDirectory;
        $this->vcrClient->start(sprintf('%s/cassettes/%s.json', rtrim($directory, '/'), $name));
        $this->vcrCaseActive = true;
    }

    protected function skipWithRecordingProxy(string $reason): void
    {
        if (VcrControlClient::mode() !== 'live') {
            $this->markTestSkipped('Runs only live, without the recording proxy: ' . $reason);
        }
    }

    /**
     * @return S3Client
     */
    protected static function s3Client(): S3Client
    {
        return new S3Client([
            'region' => getenv(self::UPDATE_AWS_REGION),
            'version' => '2006-03-01',
            'credentials' => [
                'key' => getenv(self::UPDATE_AWS_S3_ACCESS_KEY_ENV),
                'secret' => getenv(self::UPDATE_AWS_S3_SECRET_KEY_ENV),
            ],
        ]);
    }

    /**
     * @param string $key
     * @return string
     */
    protected static function getS3FileLastModified(string $key): string
    {
        $id = sprintf('%s #%d %s', self::$testId, ++self::$lastModifiedCalls, $key);
        if (VcrControlClient::isReplay()) {
            $snapshot = self::readLastModifiedSnapshot();
            if (!isset($snapshot[$id])) {
                throw new RuntimeException(sprintf(
                    'No recorded LastModified for "%s" in %s: record the tests again.',
                    $id,
                    self::LAST_MODIFIED_SNAPSHOT
                ));
            }
            return $snapshot[$id];
        }

        $headObject = self::s3Client()->headObject([
            'Bucket' => getenv(self::AWS_S3_BUCKET_ENV),
            'Key' => $key,
        ]);
        $lastModified = $headObject['LastModified']->format('U');

        if (VcrControlClient::mode() === 'record') {
            $snapshot = self::readLastModifiedSnapshot();
            $snapshot[$id] = $lastModified;
            ksort($snapshot);
            file_put_contents(
                self::LAST_MODIFIED_SNAPSHOT,
                json_encode($snapshot, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES) . "\n"
            );
        }
        return $lastModified;
    }

    /**
     * @return array<string, string>
     */
    private static function readLastModifiedSnapshot(): array
    {
        if (!file_exists(self::LAST_MODIFIED_SNAPSHOT)) {
            return [];
        }
        return (array) json_decode((string) file_get_contents(self::LAST_MODIFIED_SNAPSHOT), true);
    }

    /**
     * @param string $testDirectory
     * @param array $processedFiles
     * @param string|null $forceTimestamp
     * @throws JsonHelper\JsonHelperException
     */
    protected static function writeOutStateFile(
        string $testDirectory,
        array $processedFiles,
        string $forceTimestamp = null
    ): void {
        self::writeStateFile(
            sprintf('%s/expected/data/out/state.json', $testDirectory),
            $processedFiles,
            $forceTimestamp
        );
    }

    /**
     * @param string $testDirectory
     * @param array $processedFiles
     * @param string|null $forceTimestamp
     * @throws JsonHelper\JsonHelperException
     */
    protected static function writeInStateFile(
        string $testDirectory,
        array $processedFiles,
        string $forceTimestamp = null
    ): void {
        self::writeStateFile(
            sprintf('%s/source/data/in/state.json', $testDirectory),
            $processedFiles,
            $forceTimestamp
        );
    }

    /**
     * @param array $messages
     * @return string
     */
    protected static function convertToStdout(array $messages): string
    {
        return implode(PHP_EOL, $messages) . PHP_EOL;
    }

    /**
     * @param Temp $temp
     * @param array $config
     * @throws JsonHelper\JsonHelperException
     */
    protected static function writeConfigFile(Temp $temp, array $config): void
    {
        JsonHelper::writeFile($temp->getTmpFolder() . '/config.json', $config);
    }

    /**
     * @param string $fileName
     * @param array $processedFiles
     * @param string|null $forceTimestamp
     * @throws JsonHelper\JsonHelperException
     */
    private static function writeStateFile(
        string $fileName,
        array $processedFiles,
        string $forceTimestamp = null
    ): void {
        JsonHelper::writeFile($fileName, [
            'lastDownloadedFileTimestamp' => $forceTimestamp ?: self::getS3FileLastModified($processedFiles[0]),
            'processedFilesInLastTimestampSecond' => $processedFiles,
        ]);
    }
}
