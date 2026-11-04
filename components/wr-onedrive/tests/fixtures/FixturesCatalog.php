<?php

declare(strict_types=1);

namespace Keboola\OneDriveWriter\Fixtures;

use Keboola\OneDriveWriter\Exception\ResourceNotFoundException;
use Keboola\VcrTests\VcrControlClient;
use RuntimeException;

/**
 * This class stores metadata about fixtures stored in OneDrive.
 * Fixtures are uploaded at initialization from bootstrap.php.
 * Then are metadata loaded from file in functional tests.
 */
class FixturesCatalog
{
    public const
        CATALOG_FILE = __DIR__ . '/.fixturesCatalog',
        // The fixtures the VCR cassettes were recorded with; replay rebuilds the catalog from it, offline.
        SNAPSHOT_FILE = __DIR__ . '/vcr-fixtures-catalog.json',
        DATA_DIR = __DIR__ . '/data',
        BASE_DIR = '/__wr-onedrive-test-folder',
        TMP_DIR = self::BASE_DIR . '/tmp',
        // Valid
        FILE_EMPTY = self::BASE_DIR . '/valid/empty.xlsx',
        FILE_HIDDEN_SHEET = self::BASE_DIR . '/valid/hidden_sheet.xlsx',
        FILE_ONE_SHEET = self::BASE_DIR . '/valid/one_sheet.xlsx',
        FILE_MANY_SHEETS = self::BASE_DIR . '/valid/many_sheets.xlsx',
        FILE_ONLY_HEADER = self::BASE_DIR . '/valid/only_header.xlsx',
        FILE_ONLY_ONE_COLUMN = self::BASE_DIR . '/valid/only_one_column.xlsx',
        FILE_SPECIAL_CASES = self::BASE_DIR . '/valid/special_cases.xlsx',
        FILE_TABLE_OFFSET = self::BASE_DIR . '/valid/table_offset.xlsx',
        // Invalid
        FILE_CSV = self::BASE_DIR . '/invalid/csv_type.csv',
        FILE_ODS = self::BASE_DIR . '/invalid/ods_type.ods',
        FILE_ODT = self::BASE_DIR . '/invalid/odt_type.odt',
        FILE_XLS = self::BASE_DIR . '/invalid/xls_type.xls';

    private Drive $meDrive;

    private ?string $sharePointSiteName;

    private ?Drive $sharePointDrive;

    private string $envHash;

    public static function initialize(): void
    {
        // Initialization is slow, run only once
        $envHash = self::generateEnvHash();
        if (file_exists(self::CATALOG_FILE)) {
            $catalog = self::load();
            if ($envHash === $catalog->getEnvHash()) {
                // No changes in environment => initialization is not needed
                return;
            }
        }

        $utils = new FixturesUtils();

        // Info
        FixturesUtils::log('');
        FixturesUtils::log('Uploading fixtures to OneDrive');
        FixturesUtils::log('PLEASE CLOSE ALL OPENED FILES ON OneDrive!!!');

        // Me drive
        $meDriveId = $utils->getMeDriveId();
        FixturesUtils::log('');
        FixturesUtils::log('Uploading fixtures to me Drive:');
        $meDriveFiles = iterator_to_array($utils->uploadRecursive($meDriveId, __DIR__ . '/data'));
        $meDrive = new Drive($meDriveId, $meDriveFiles);

        // Share point drive
        /** @var string|null $sharePointSiteName */
        $sharePointSiteName = getenv('TEST_SHAREPOINT_SITE') ?: null;
        if ($sharePointSiteName) {
            FixturesUtils::log('');
            FixturesUtils::log('Env variable TEST_SHAREPOINT_SITE is set.');
            FixturesUtils::log("Loading drive id for SharePoint site: \"{$sharePointSiteName}\"");
            FixturesUtils::log('Uploading fixtures to SharePoint drive:');
            $sharePointDriveId = $utils->getSharePointSiteDriveId($sharePointSiteName);
            $sharePointDriveFiles = iterator_to_array($utils->uploadRecursive($sharePointDriveId, __DIR__ . '/data'));
            $sharePointDrive = new Drive($sharePointDriveId, $sharePointDriveFiles);
        } else {
            FixturesUtils::log('');
            FixturesUtils::log('Env variable TEST_SHAREPOINT_SITE is not set.');
            FixturesUtils::log('SKIPPED upload of fixtures to SharePoint drive.');
            $sharePointSiteName = null;
            $sharePointDrive = null;
        }

        $catalog = new self($meDrive, $sharePointSiteName, $sharePointDrive, $envHash);
        $catalog->store();

        FixturesUtils::log('sleep 60s');
        sleep(60);
    }

    /**
     * Replay: rebuild the catalog from the snapshot written when the cassettes were recorded. No OneDrive calls.
     */
    public static function initializeFromSnapshot(): void
    {
        if (!file_exists(self::SNAPSHOT_FILE)) {
            throw new RuntimeException(sprintf(
                'Missing "%s": record the cassettes first (VCR_MODE=record).',
                self::SNAPSHOT_FILE
            ));
        }
        $data = json_decode((string) file_get_contents(self::SNAPSHOT_FILE), true, 512, JSON_THROW_ON_ERROR);
        assert(is_array($data));
        $sharePointDrive = is_array($data['sharePointDrive']) ? Drive::fromArray($data['sharePointDrive']) : null;
        $siteName = is_string($data['sharePointSiteName']) ? $data['sharePointSiteName'] : null;
        $catalog = new self(Drive::fromArray((array) $data['meDrive']), $siteName, $sharePointDrive, 'vcr-replay');
        $catalog->store();
    }

    /**
     * Record: keep the uploaded fixtures' ids next to the cassettes that use them.
     */
    public function storeSnapshot(): void
    {
        $data = [
            'meDrive' => $this->meDrive->toArray(),
            'sharePointSiteName' => $this->sharePointSiteName,
            'sharePointDrive' => $this->sharePointDrive ? $this->sharePointDrive->toArray() : null,
        ];
        file_put_contents(
            self::SNAPSHOT_FILE,
            json_encode($data, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR) . "\n"
        );
    }

    public static function load(): self
    {
        if (!file_exists(self::CATALOG_FILE)) {
            throw new RuntimeException(
                'FixturesCatalog is not initialized. You should call initialize() from bootstrap.php.'
            );
        }

        $catalog = unserialize((string) file_get_contents(self::CATALOG_FILE));
        assert($catalog instanceof self);
        // Replay is offline: the temporary files of a case come from its cassette, there is nothing to clear.
        if (!VcrControlClient::isReplay()) {
            $catalog->clearTmp();
        }

        return $catalog;
    }

    public function store(): void
    {
        file_put_contents(self::CATALOG_FILE, serialize($this));
    }

    public function clearTmp(): void
    {
        $api = new FixturesApi();
        try {
            $api->delete($api->pathToUrl($this->getMeDriveId(), self::TMP_DIR));
        } catch (\Throwable $e) {
            FixturesUtils::log(
                'Warning, cannot clear tmp dir in site drive. Probably API random lock problem.'
            );
        }

        $sharePointDrive = $this->getSharePointDrive();
        if ($sharePointDrive) {
            try {
                $api->delete($api->pathToUrl($sharePointDrive->getDriveId(), self::TMP_DIR));
            } catch (\Throwable $e) {
                FixturesUtils::log(
                    'Warning, cannot clear tmp dir in site drive. Probably API random lock problem.'
                );
            }
        }
    }

    protected function __construct(Drive $meDrive, ?string $siteName, ?Drive $siteDrive, string $envHash)
    {
        $this->meDrive = $meDrive;
        $this->sharePointSiteName = $siteName;
        $this->sharePointDrive = $siteDrive;
        $this->envHash = $envHash;
    }

    public function getDrive(): Drive
    {
        return $this->getSharePointDrive() ?? $this->getMeDrive();
    }

    public function getDriveId(): string
    {
        return $this->getDrive()->getDriveId();
    }

    public function getMeDrive(): Drive
    {
        return $this->meDrive;
    }

    public function getMeDriveId(): string
    {
        return $this->meDrive->getDriveId();
    }

    public function getSharePointSiteName(): ?string
    {
        return $this->sharePointSiteName;
    }

    public function getSharePointDrive(): ?Drive
    {
        return $this->sharePointDrive;
    }

    public function getEnvHash(): string
    {
        return $this->envHash;
    }

    private static function generateEnvHash(): string
    {
        $envFingerPrint = getenv('TEST_SHAREPOINT_SITE') ?? ''; // TEST_SHAREPOINT_SITE is optional

        $requiredEnVars = [
            'OAUTH_APP_NAME',
            'OAUTH_APP_ID',
            'OAUTH_APP_SECRET',
            'OAUTH_ACCESS_TOKEN',
            'OAUTH_REFRESH_TOKEN',
        ];

        // Check environment and create env hash
        foreach ($requiredEnVars as $var) {
            $value = getenv($var);
            if (empty($value)) {
                throw new RuntimeException(sprintf('Missing environment var "%s".', $var));
            }
            $envFingerPrint .= $var . ':' . $value . '|';
        }

        return md5($envFingerPrint);
    }
}
