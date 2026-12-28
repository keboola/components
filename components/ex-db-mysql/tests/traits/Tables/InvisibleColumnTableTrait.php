<?php

declare(strict_types=1);

namespace Keboola\DbExtractor\TraitTests\Tables;

use Keboola\DbExtractor\TraitTests\CreateTableTrait;
use Keboola\DbExtractor\TraitTests\InsertRowsTrait;

/**
 * A table with an INVISIBLE generated column, which `SELECT *` does not return (MySQL 8.0.23+).
 */
trait InvisibleColumnTableTrait
{
    use CreateTableTrait;
    use InsertRowsTrait;

    public function createInvisibleColumnTable(string $name = 'invisible_column'): void
    {
        $this->createTable($name, [
            'id' => 'INT NOT NULL PRIMARY KEY',
            'email' => 'VARCHAR(255) NOT NULL',
            'serviceEmail' => 'VARCHAR(255) GENERATED ALWAYS AS (email) VIRTUAL INVISIBLE',
        ]);
        $this->insertRows($name, ['id', 'email'], [[1, 'a@example.com'], [2, 'b@example.com']]);
    }
}
