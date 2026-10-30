<?php

declare(strict_types=1);

namespace Keboola\CuratedDataExtractor;

use Keboola\StorageApi\Client;

class StorageBrowser
{
    private const STORAGE_PATH_PREFIX = '/v2/storage/';

    private const TABLE_LIST_PATH = 'branch/default/table-list?include=metadata';

    private const NAME_PROVIDER = 'keboola.ex-curated-data';

    /**
     * @var Client
     */
    private $client;

    public function __construct(Client $client)
    {
        $this->client = $client;
    }

    public function getDataSets() : array
    {
        $dataSets = [];
        foreach ($this->listTables() as $table) {
            $name = $this->getMetadataValue($table['metadata'] ?? [], self::NAME_PROVIDER, 'KBC.name');
            if ($name) {
                $description = $table['description'] ?? null;
                $dataSets[$table['id']] = [
                    'id' => $table['id'],
                    'name' => $name,
                    'description' => $description === '' ? null : $description,
                ];
            }
        }
        return $dataSets;
    }

    /**
     * Lists all tables through the cursor-paginated table list; the item `description` is the native table description.
     */
    private function listTables() : array
    {
        $tables = [];
        $path = self::TABLE_LIST_PATH;
        while ($path !== null) {
            $page = $this->client->apiGet($path);
            foreach ($page['data'] as $table) {
                $tables[] = $table;
            }
            $next = $page['links']['next'] ?? null;
            $path = $next === null ? null : $this->toStoragePath($next);
        }
        return $tables;
    }

    /**
     * Reduces an absolute `links.next` URL to the path and query the client appends to its Storage URL.
     */
    private function toStoragePath(string $url) : string
    {
        $path = (string) parse_url($url, PHP_URL_PATH);
        $query = parse_url($url, PHP_URL_QUERY);
        $position = strpos($path, self::STORAGE_PATH_PREFIX);
        if ($position === false) {
            throw new \UnexpectedValueException(sprintf('Unexpected pagination link in the table list: %s', $url));
        }
        $relative = substr($path, $position + strlen(self::STORAGE_PATH_PREFIX));
        return $query === null ? $relative : $relative . '?' . $query;
    }

    private function getMetadataValue(array $metadata, string $provider, string $key) : ?string
    {
        foreach ($metadata as $item) {
            if (($item['provider'] == $provider) && ($item['key'] == $key)) {
                return $item['value'];
            }
        }
        return null;
    }
}
