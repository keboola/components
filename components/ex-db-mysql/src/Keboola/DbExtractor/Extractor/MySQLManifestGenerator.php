<?php

declare(strict_types=1);

namespace Keboola\DbExtractor\Extractor;

use Keboola\Component\Manifest\ManifestManager\Options\OutTable\ManifestOptions;
use Keboola\DbExtractor\Adapter\Metadata\MetadataProvider;
use Keboola\DbExtractor\Adapter\ValueObject\ExportResult;
use Keboola\DbExtractor\Configuration\ValueObject\MySQLExportConfig;
use Keboola\DbExtractor\Manifest\DefaultManifestGenerator;
use Keboola\DbExtractor\TableResultFormat\Metadata\Manifest\ManifestSerializer;
use Keboola\DbExtractorConfig\Configuration\ValueObject\ExportConfig;

class MySQLManifestGenerator extends DefaultManifestGenerator
{
    /** Table metadata without INVISIBLE columns, matching what `SELECT *` returns */
    private ?MetadataProvider $selectAllMetadataProvider;

    public function __construct(
        MetadataProvider $metadataProvider,
        ManifestSerializer $manifestSerializer,
        string $extractorClass,
        ?MetadataProvider $selectAllMetadataProvider = null,
    ) {
        parent::__construct($metadataProvider, $manifestSerializer, $extractorClass);
        $this->selectAllMetadataProvider = $selectAllMetadataProvider;
    }

    public function generate(ExportConfig $exportConfig, ExportResult $exportResult, bool $legacy = false): array
    {
        // Opt-in only: existing typed tables were created with STRING columns for these types
        if ($exportConfig instanceof MySQLExportConfig
            && $exportConfig->hasQuery()
            && $exportConfig->hasQueryNativeTypes()
        ) {
            $exportResult = new ExportResult(
                $exportResult->getCsvPath(),
                $exportResult->getRowsCount(),
                new MySQLQueryMetadata($exportResult->getQueryMetadata()),
                $exportResult->hasCsvHeader(),
                $exportResult->getIncFetchingColMaxValue(),
            );
        }

        return parent::generate($exportConfig, $exportResult, $legacy);
    }

    protected function generateColumnsFromTableMetadata(
        ManifestOptions $manifestOptions,
        ExportConfig $exportConfig,
        bool $legacy = false,
    ): void {
        if ($exportConfig->hasColumns() || $this->selectAllMetadataProvider === null) {
            parent::generateColumnsFromTableMetadata($manifestOptions, $exportConfig, $legacy);
            return;
        }

        // An export without a column list runs `SELECT *`, so its manifest must not list INVISIBLE columns
        $metadataProvider = $this->metadataProvider;
        $this->metadataProvider = $this->selectAllMetadataProvider;
        try {
            parent::generateColumnsFromTableMetadata($manifestOptions, $exportConfig, $legacy);
        } finally {
            $this->metadataProvider = $metadataProvider;
        }
    }
}
