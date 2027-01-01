<?php

declare(strict_types=1);

namespace Keboola\OneDriveExtractor\Api;

use Keboola\OneDriveExtractor\Exception\AccessDeniedException;
use Keboola\OneDriveExtractor\Exception\ApiServerException;
use Keboola\OneDriveExtractor\Exception\BadRequestException;
use Keboola\OneDriveExtractor\Exception\BatchRequestException;
use Keboola\OneDriveExtractor\Exception\GatewayTimeoutException;
use Keboola\OneDriveExtractor\Exception\InvalidSessionException;
use Keboola\OneDriveExtractor\Exception\NotSupportedException;
use Normalizer;
use GuzzleHttp\Exception\RequestException;
use InvalidArgumentException;
use Keboola\Component\JsonHelper;
use Keboola\OneDriveExtractor\Exception\InvalidFileTypeException;
use Keboola\OneDriveExtractor\Exception\ResourceNotFoundException;
use Psr\Http\Message\MessageInterface;
use Throwable;

class Helpers
{
    private const SERVER_ERROR_CODES = [429, 500, 502, 503];

    public static function isFilePath(string $str): bool
    {
        // Relative or absolute path
        return preg_match('~^(/?[^/]+)?(/[^/]+)+$~ui', $str) === 1;
    }

    public static function isDriveFilePath(string $str): bool
    {
        try {
            self::explodeDriveFilePath($str);
            return true;
        } catch (InvalidArgumentException $e) {
            return false;
        }
    }

    public static function isSiteFilePath(string $str): bool
    {
        try {
            self::explodeSiteFilePath($str);
            return true;
        } catch (InvalidArgumentException $e) {
            return false;
        }
    }

    public static function isHttpsUrl(string $str): bool
    {
        return preg_match('~^https://~', $str) === 1;
    }

    public static function explodeDriveFilePath(string $str): array
    {
        preg_match('~^drive://([^/]+)/(.+)$~', $str, $m);
        if (!$m) {
            throw new InvalidArgumentException('Input not match regexp.');
        }
        $site = urldecode(rtrim($m[1], '/'));
        $path = $m[2];
        return [$site, $path];
    }

    public static function explodeSiteFilePath(string $str): array
    {
        preg_match('~^site://([^/]+)/(.+)$~', $str, $m);
        if (!$m) {
            throw new InvalidArgumentException('Input not match regexp.');
        }
        $site = urldecode(rtrim($m[1], '/'));
        $path = $m[2];
        return [$site, $path];
    }

    public static function processRequestException(Throwable $e): Throwable
    {
        $error = Helpers::getErrorFromRequestException($e);

        if ($error === 'AccessDenied: Could not obtain a WAC access token.') {
            $msg = 'It looks like the specified file is not in the "XLSX" Excel format. Error: "%s"';
            return new InvalidFileTypeException(sprintf($msg, $error), 0, $e);
        } elseif (($error && strpos($error, 'AccessDenied: Access denied') === 0)
            || in_array($e->getCode(), [401, 403])
        ) {
            return new AccessDeniedException($error ?? $e->getMessage(), $e->getCode(), $e);
        } elseif ($e->getCode() === 404 || ($error && strpos($error, 'ItemNotFound:') === 0)) {
            // BadRequest, eg. bad fileId, "-1, Microsoft.SharePoint.Client.ResourceNotFoundException"
            return new ResourceNotFoundException(
                'Not found error. Please check configuration. ' .
                'It can be caused by typo in an ID, or resource doesn\'t exists.',
                $e->getCode(),
                $e
            );
        } elseif ($error && strpos($error, 'BadRequest: ') === 0) {
            // eg. BadRequest: Tenant does not have a SPO license.
            return new BadRequestException($error, $e->getCode(), $e);
        } elseif ($error && strpos($error, 'InvalidSession:') === 0) {
            return new InvalidSessionException(
                'OneDrive API session expired or is invalid. ' .
                'The request will be retried automatically. ' .
                'API error: ' . $error,
                $e->getCode(),
                $e
            );
        } elseif ($e->getCode() === 400) {
            // BadRequest, eg. bad fileId, "-1, Microsoft.SharePoint.Client.InvalidClientQueryException"
            return new BadRequestException(
                'Bad request error. Please check configuration. ' .
                'It can be caused by typo in an ID, or resource doesn\'t exists.',
                $e->getCode(),
                $e
            );
        } elseif ($e->getCode() === 501) {
            $message = $error ?? $e->getMessage();
            return new NotSupportedException(
                'Operation not supported by API:' . $message,
                $e->getCode(),
                $e
            );
        } elseif ($e->getCode() === 504) {
            return new GatewayTimeoutException(
                'Gateway Timeout Error. The Microsoft OneDrive API has some problems. ' .
                'Please try again later.',
                $e->getCode(),
                $e
            );
        }

        return $e;
    }

    /**
     * Converts a retryable HTTP error that survived all retries (eg. 429, 5xx) into a user error.
     * It is a temporary problem on the Microsoft side. Other exceptions are returned unchanged.
     */
    public static function processRetryFailedException(Throwable $e): Throwable
    {
        if (!$e instanceof RequestException || !in_array($e->getCode(), self::SERVER_ERROR_CODES, true)) {
            return $e;
        }

        $error = self::getErrorFromRequestException($e);
        return new ApiServerException(
            sprintf(
                'Microsoft is temporarily unavailable (HTTP %d), try again later.%s',
                $e->getCode(),
                $error ? ' API error: "' . $error . '".' : ''
            ),
            $e->getCode(),
            $e
        );
    }

    public static function getErrorFromRequestException(Throwable $exception): ?string
    {
        if ($exception instanceof RequestException) {
            /** @var null|MessageInterface $response */
            $response = $exception->getResponse();
            if ($response === null) {
                return null;
            }
            $stream = $response->getBody();
            $stream->rewind();
            $contents = $stream->getContents();
        } elseif ($exception instanceof BatchRequestException) {
            $contents = null;
        } else {
            return null;
        }

        try {
            $body = $contents === null ? $exception->getBody() : JsonHelper::decode($contents);
            $error = $body['error'];
            return sprintf('%s: %s', ucfirst($error['code']), $error['message']);
        } catch (Throwable $jsonException) {
            return null;
        }
    }

    /**
     * Extracts "driveItem" resources from a Microsoft Graph Search API response.
     *
     * The response is nested: value[].hitsContainers[].hits[].resource
     * See: https://learn.microsoft.com/en-us/graph/api/search-query
     *
     * Every level is checked, because the shape depends on the entity type
     * and on the permissions of the signed-in user.
     *
     * @return array<int, array> list of driveItem resources
     */
    public static function extractDriveItemsFromSearchResponse(array $body): array
    {
        $items = [];

        $searchResponses = $body['value'] ?? null;
        if (!is_array($searchResponses)) {
            return $items;
        }

        foreach ($searchResponses as $searchResponse) {
            $containers = is_array($searchResponse) ? ($searchResponse['hitsContainers'] ?? null) : null;
            if (!is_array($containers)) {
                continue;
            }

            foreach ($containers as $container) {
                $hits = is_array($container) ? ($container['hits'] ?? null) : null;
                if (!is_array($hits)) {
                    continue;
                }

                foreach ($hits as $hit) {
                    $resource = is_array($hit) ? ($hit['resource'] ?? null) : null;
                    if (is_array($resource)) {
                        $items[] = $resource;
                    }
                }
            }
        }

        return $items;
    }

    /**
     * Converts a user search string to a KQL query string for the Graph Search API.
     *
     * The string is used as a quoted phrase, so characters with a special meaning
     * in KQL (eg. ":" or "AND") cannot change the query.
     * KQL syntax: https://learn.microsoft.com/en-us/sharepoint/dev/general-development/keyword-query-language-kql
     */
    public static function toKqlPhrase(string $str): string
    {
        return '"' . str_replace('"', ' ', $str) . '"';
    }

    public static function replaceParamsInUri(string $uri, array $params): string
    {
        // Replace params
        foreach ($params as $key => $value) {
            $uri = str_replace("{{$key}}", urlencode((string) $value), $uri);
        }
        return $uri;
    }

    public static function convertPathToApiFormat(string $path): string
    {
        // API use special path format:
        // eg. root path: /me/drive/root/children ... output of this fn is "/"
        // eg. absolute path /me/drive/root:/path/to/folder:/children ... output of this fn is ":/path/to/folder:/"
        $path = trim($path, '/');
        $path = $path ? (":/{$path}:/") : '/';
        return $path;
    }

    public static function toAscii(string $str): string
    {
        $str = (string) Normalizer::normalize($str, Normalizer::FORM_D);
        $str = (string) preg_replace('~\pM~u', '', $str);
        $str = (string) preg_replace('~[^a-zA-Z0-9\-.]+~', '_', $str);
        $str = trim($str, '_');
        return $str;
    }

    public static function truncate(string $value, int $maxLength = 20): string
    {
        return mb_strlen($value) > $maxLength ? mb_substr($value, 0, $maxLength) . '...' : $value;
    }

    public static function formatIterable(iterable $values, int $maxItems = 20, int $strLength = 30): string
    {
        $out = '';
        $i = 0;
        foreach ($values as $value) {
            // Append '...' if there are more items
            if ($i >= $maxItems) {
                $out .= ', ...';
                break;
            }

            // Truncate item length
            $value = self::truncate($value, $strLength);

            $out .= $i === 0 ? "\"{$value}\"" : ", \"{$value}\"";
            $i++;
        }

        return $out;
    }

    /**
     * Convert Excel column name to it int position.
     * See https://stackoverflow.com/questions/848147
     * Eg. A => 1, B => 2, AA => 27, ...
     */
    public static function columnStrToInt(string $columnName): int
    {
        if ($columnName === '') {
            throw new InvalidArgumentException('Column name cannot be empty.');
        }

        $columnName = strtoupper($columnName);
        $columnNumber = 0;
        $pow = 1;
        foreach (array_reverse(str_split($columnName)) as $letter) {
            if (!preg_match('~^[A-Z]$~', $letter)) {
                throw new InvalidArgumentException(sprintf('Unexpected letter, expected A-Z, given: "%s"', $letter));
            }
            $columnNumber += (ord($letter) - 65 + 1) * $pow;
            $pow *= 26;
        }

        return $columnNumber;
    }
}
