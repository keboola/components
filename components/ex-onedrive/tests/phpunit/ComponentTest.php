<?php

declare(strict_types=1);

namespace Keboola\OneDriveExtractor\Tests;

use ArrayObject;
use GuzzleHttp\Exception\RequestException;
use GuzzleHttp\Psr7\Request;
use GuzzleHttp\Psr7\Response;
use Keboola\OneDriveExtractor\Component;
use Keboola\OneDriveExtractor\Exception\ApiServerException;
use PHPUnit\Framework\TestCase;
use ReflectionClass;
use ReflectionProperty;
use Throwable;

class ComponentTest extends TestCase
{
    public function testServerErrorAfterRetriesIsUserError(): void
    {
        $exception = new RequestException(
            'Server error',
            new Request('GET', '/me/drive'),
            new Response(503, [], 'Service Unavailable')
        );

        $component = $this->createFailingComponent($exception);

        $this->expectException(ApiServerException::class);
        $this->expectExceptionMessage('try again later');
        $component->execute();
    }

    private function createFailingComponent(Throwable $exception): Component
    {
        $class = new class extends Component {
            public Throwable $exception;

            public function __construct()
            {
            }

            public function isSyncAction(): bool
            {
                return false;
            }

            protected function run(): void
            {
                throw $this->exception;
            }

            protected function writeOutputStateToFile(array $state): void
            {
            }
        };
        $component = (new ReflectionClass($class))->newInstanceWithoutConstructor();
        $component->exception = $exception;
        $property = new ReflectionProperty(Component::class, 'stateObject');
        $property->setAccessible(true);
        $property->setValue($component, new ArrayObject());
        return $component;
    }
}
