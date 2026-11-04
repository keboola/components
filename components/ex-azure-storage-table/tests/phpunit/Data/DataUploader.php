<?php

declare(strict_types=1);

namespace Keboola\AzureStorageTableExtractor\Tests\Data;

use Generator;
use DateTimeImmutable;
use SplFileInfo;
use RuntimeException;
use MicrosoftAzure\Storage\Table\Models\EdmType;
use MicrosoftAzure\Storage\Common\Exceptions\ServiceException;
use MicrosoftAzure\Storage\Table\Internal\ITable;
use MicrosoftAzure\Storage\Table\Models\Entity;
use MicrosoftAzure\Storage\Table\TableRestProxy;
use Symfony\Component\Finder\Finder;
use Keboola\Csv\CsvReader;

class DataUploader
{
    private ITable $client;

    public function __construct()
    {
        $this->client = TableRestProxy::createTableService((string) getenv('CONNECTION_STRING'));
    }

    public function uploadFromDir(string $dir): void
    {
        $finder = new Finder();
        $csvFiles = $finder->files()->in($dir)->name('*.csv');
        foreach ($csvFiles as $csvFile) {
            $this->upload($csvFile);
        }
    }

    public function upload(SplFileInfo $csvFile): void
    {
        $tableName = (string) preg_replace('~\.csv$~', '', $csvFile->getFilename());
        $this->createTable($tableName);

        printf('Inserting rows from "%s" to table "%s" ... ', $csvFile->getFilename(), $tableName);
        $csvReader = new CsvReader($csvFile->getPathname());
        $csvIterator = new \NoRewindIterator($csvReader);
        $header = $csvReader->getHeader();
        $csvIterator->next(); // skip header

        // One request per row, not a batch: the Azurite emulator cannot parse this SDK's batch requests.
        foreach ($csvIterator as $row) {
            $this->client->insertOrReplaceEntity($tableName, $this->rowToEntity($row, $header));
        }
        echo "OK\n";
    }

    public function uploadBigTable(): void
    {
        $tableName = 'bigtable';
        $this->createTable($tableName);

        printf('Inserting rows to "%s" ... ', $tableName);
        $entities = $this->generateEntities();
        $rowsPerPartition = 1000;
        $partitionIndex = 1;
        while ($entities->valid()) {
            for ($i = 0; $i < $rowsPerPartition && $entities->valid(); $i++) {
                /** @var Entity $entity */
                $entity = $entities->current();
                $entity->setPartitionKey($entity->getPartitionKey() . '_' . $partitionIndex);
                $this->client->insertOrReplaceEntity($tableName, $entity);
                $entities->next();
            }
            $partitionIndex++;
            echo '+';
        }

        echo " OK\n";
    }

    private function createTable(string $tableName): void
    {
        printf('Creating table "%s" ... ', $tableName);
        try {
            $this->client->createTable($tableName);
            echo "OK\n";
        } catch (ServiceException $e) {
            if (strpos($e->getMessage(), 'already exists') !== false) {
                echo "EXISTS\n";
                return;
            }

            if (strpos($e->getMessage(), 'not supported for serverless accounts.') !== false) {
                throw new RuntimeException(sprintf(
                    'Database is running in the serverless mode. Cannot create table. ' .
                    'Please create table "%s" manually in the Azure Portal.',
                    $tableName
                ));
            }

            throw $e;
        }
    }

    private function rowToEntity(array &$row, array &$header): Entity
    {
        $entity = new Entity();
        foreach ($row as $index => $cell) {
            // Ignore empty cells
            if ($cell === '') {
                continue;
            }

            $key = $header[$index];
            if ($key === 'PartitionKey' || $key === 'RowKey') {
                $value = $cell;
                $type = null;
            } else {
                [$type, $value] = $this->explodeTypeAndValue($cell);
                // Convert datetime
                if ($type === EdmType::DATETIME) {
                    $date = $value;
                    $value = DateTimeImmutable::createFromFormat('Y-m-d\TH:i:s', $date);
                    if (!$value) {
                        throw new RuntimeException(sprintf('Invalid date: "%s".', $date));
                    }
                } elseif ($type === EdmType::BOOLEAN) {
                    $value = $value === '1';
                }
            }

            if ($key === 'PartitionKey') {
                $entity->setPartitionKey((string) $value);
            } elseif ($key === 'RowKey') {
                $entity->setRowKey((string) $value);
            } else {
                $entity->addProperty($key, $type, $value);
            }
        }

        return $entity;
    }

    /**
     * @return Generator|Entity[]
     */
    public function generateEntities(): Generator
    {
        for ($id = 1; $id <= 10000; $id++) {
            $entity = new Entity();
            $entity->setPartitionKey('my-partition');
            $entity->setRowKey((string) $id);
            $entity->addProperty('rowId', EdmType::STRING, sprintf('%020d', $id));
            $entity->addProperty('rand1', EdmType::STRING, (string) rand(1, 1000));
            $entity->addProperty('rand2', EdmType::INT32, rand(1, 1000));
            yield $entity;
        }
    }

    private function explodeTypeAndValue(string $cell): array
    {
        return explode(':', $cell, 2);
    }
}
