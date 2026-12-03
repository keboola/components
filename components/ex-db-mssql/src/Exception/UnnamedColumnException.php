<?php

declare(strict_types=1);

namespace Keboola\DbExtractor\Exception;

use Keboola\DbExtractor\Adapter\Exception\UserException;

class UnnamedColumnException extends UserException
{
    /**
     * @param int $position 1-based position of the column in the query result
     */
    public function __construct(int $position)
    {
        parent::__construct(sprintf(
            'Column %d of the query result has no name. Name it in the query, for example: '
            . 'SELECT COUNT(*) AS row_count.',
            $position,
        ));
    }

    /**
     * Same rule as ColumnBuilder::setName(), which trims the name and refuses an empty one.
     */
    public static function isUnnamed(mixed $name): bool
    {
        if ($name === null) {
            return true;
        }

        return is_scalar($name) && trim((string) $name) === '';
    }
}
