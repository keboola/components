<?php

declare(strict_types=1);

namespace Keboola\OneDriveExtractor\Tests;

use Keboola\OneDriveExtractor\Api\Api;
use Keboola\OneDriveExtractor\Exception\AccessDeniedException;
use Keboola\OneDriveExtractor\Exception\ResourceNotFoundException;
use Microsoft\Graph\Http\GraphResponse;
use PHPUnit\Framework\Assert;
use PHPUnit\Framework\MockObject\MockObject;
use PHPUnit\Framework\TestCase;
use Psr\Log\NullLogger;
use Throwable;

class BatchRequestTest extends TestCase
{
    public function testFailedRequestIsThrown(): void
    {
        $batch = $this->createApi(404, ['error' => ['code' => 'itemNotFound', 'message' => 'Item not found']])
            ->createBatchRequest();
        $batch->addRequest('/drives/1/items/2');

        $this->expectException(ResourceNotFoundException::class);
        iterator_to_array($batch->execute());
    }

    public function testAccessDeniedIsThrown(): void
    {
        $batch = $this->createApi(403, ['error' => ['code' => 'accessDenied', 'message' => 'Access denied']])
            ->createBatchRequest();
        $batch->addRequest('/drives/1/items/2');

        $this->expectException(AccessDeniedException::class);
        iterator_to_array($batch->execute());
    }

    public function testFailedRequestWithExceptionProcessorIsNotThrown(): void
    {
        $processed = [];
        $batch = $this->createApi(404, ['error' => ['code' => 'itemNotFound', 'message' => 'Item not found']])
            ->createBatchRequest();
        $batch->addRequest('/drives/1/items/2', [], null, function (Throwable $e) use (&$processed): void {
            $processed[] = $e;
        });

        Assert::assertCount(0, iterator_to_array($batch->execute()));
        Assert::assertCount(1, $processed);
    }

    public function testSuccessfulRequest(): void
    {
        $batch = $this->createApi(200, ['value' => 'ok'])->createBatchRequest();
        $batch->addRequest('/drives/1/items/2');

        Assert::assertSame([['value' => 'ok']], iterator_to_array($batch->execute()));
    }

    private function createApi(int $status, array $body): Api
    {
        $response = $this->createMock(GraphResponse::class);
        $response->method('getBody')->willReturn([
            'responses' => [['id' => '1', 'status' => $status, 'body' => $body]],
        ]);
        $response->method('getNextLink')->willReturn(null);

        /** @var Api&MockObject $api */
        $api = $this->getMockBuilder(Api::class)
            ->disableOriginalConstructor()
            ->onlyMethods(['post', 'logger', 'maxAttempts'])
            ->getMock();
        $api->method('post')->willReturn($response);
        $api->method('logger')->willReturn(new NullLogger());
        $api->method('maxAttempts')->willReturn(1);

        return $api;
    }
}
