<?php

declare(strict_types=1);

namespace Keboola\TelemetryData;

use Doctrine\DBAL\Connection;
use Doctrine\DBAL\Driver;
use Doctrine\DBAL\Platforms\AbstractPlatform;
use Keboola\TableBackendUtils\Connection\Snowflake\Exception\PrivateKeyStringIsNotValid;
use Keboola\TableBackendUtils\Connection\Snowflake\SnowflakeConnection;
use Keboola\TableBackendUtils\Connection\Snowflake\SnowflakeDriver;
use Keboola\TableBackendUtils\Connection\Snowflake\SnowflakeDSNGenerator;
use Keboola\TableBackendUtils\Connection\Snowflake\SnowflakeExceptionConverter;
use Keboola\TableBackendUtils\Connection\Snowflake\SnowflakePlatform;
use Keboola\TableBackendUtils\Connection\Snowflake\SnowflakeSchemaManager;

/**
 * Snowflake driver of table-backend-utils plus ";preserve_underscores_in_hostname=true" in the DSN:
 * ODBC 4.x would otherwise rewrite "_" to "-" in the host, which broke hosts with underscores that worked on 3.x.
 * The DSN generator of table-backend-utils 3.0.0 rejects unknown options, so the flag is appended here.
 */
class SnowflakeUnderscoreDriver implements Driver
{
    private ?string $certFilePath = null;

    private SnowflakeDriver $inner;

    public function __construct()
    {
        $this->inner = new SnowflakeDriver();
    }

    /**
     * @param array{
     *     'host':string,
     *     'user':string,
     *     'password'?:string,
     *     'privateKey'?:string,
     *     'privateKeyPath'?:string,
     *     'port'?:string,
     *     'warehouse'?:string,
     *     'database'?:string,
     *     'schema'?:string
     * } $params
     */
    // @phpstan-ignore method.childParameterType (same params as table-backend-utils SnowflakeDriver)
    public function connect(array $params): SnowflakeConnection
    {
        if (isset($params['privateKey']) && $params['privateKey'] !== '') {
            $this->certFilePath = $this->prepareAndSavePrivateKey($params['privateKey']);
            unset($params['privateKey']);
            $params['privateKeyPath'] = $this->certFilePath;
        }

        $dsn = self::buildDsn($params);

        return new SnowflakeConnection($dsn, $params['user'], $params['password'] ?? '', $params);
    }

    /**
     * @param array{
     *     'host':string,
     *     'user':string,
     *     'password'?:string,
     *     'privateKey'?:string,
     *     'privateKeyPath'?:string,
     *     'port'?:string,
     *     'warehouse'?:string,
     *     'database'?:string,
     *     'schema'?:string
     * } $params
     */
    public static function buildDsn(array $params): string
    {
        return SnowflakeDSNGenerator::generateDSN($params) . ';preserve_underscores_in_hostname=true';
    }

    public function getDatabasePlatform(): SnowflakePlatform
    {
        return $this->inner->getDatabasePlatform();
    }

    public function getSchemaManager(Connection $conn, AbstractPlatform $platform): SnowflakeSchemaManager
    {
        return $this->inner->getSchemaManager($conn, $platform);
    }

    public function getExceptionConverter(): SnowflakeExceptionConverter
    {
        return $this->inner->getExceptionConverter();
    }

    private function prepareAndSavePrivateKey(string $privateKey): string
    {
        $privateKeyResource = openssl_pkey_get_private($privateKey);
        if (!$privateKeyResource) {
            throw new PrivateKeyStringIsNotValid();
        }

        $pemPKCS8 = '';
        openssl_pkey_export($privateKeyResource, $pemPKCS8);

        $privateKeyPath = tempnam(sys_get_temp_dir(), 'snowflake_private_key_' . uniqid()) . '.p8';
        file_put_contents($privateKeyPath, $pemPKCS8);

        return $privateKeyPath;
    }

    public function __destruct()
    {
        if ($this->certFilePath !== null && file_exists($this->certFilePath)) {
            unlink($this->certFilePath);
        }
    }
}
