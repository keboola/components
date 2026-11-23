<?php

declare(strict_types=1);

namespace Keboola\GoogleSheetsWriter\Configuration;

use PHPUnit\Framework\TestCase;
use Symfony\Component\Config\Definition\Exception\InvalidConfigurationException;
use Symfony\Component\Config\Definition\Processor;

class ConfigDefinitionTest extends TestCase
{
    /**
     * @dataProvider validIdProvider
     * @param mixed $id
     */
    public function testTableIdIsAccepted($id, int $expected): void
    {
        $config = $this->process($id);

        $this->assertSame($expected, $config['tables'][0]['id']);
    }

    /**
     * @return array<string, array{0: mixed, 1: int}>
     */
    public function validIdProvider(): array
    {
        return [
            'int zero' => [0, 0],
            'int' => [12, 12],
            'string zero' => ['0', 0],
            'string' => ['12', 12],
            'string with leading zeros' => ['007', 7],
        ];
    }

    /**
     * @dataProvider invalidIdProvider
     * @param mixed $id
     */
    public function testTableIdIsRejected($id): void
    {
        $this->expectException(InvalidConfigurationException::class);
        $this->expectExceptionMessage('parameters.tables.0.id');

        $this->process($id);
    }

    /**
     * @return array<string, array{0: mixed}>
     */
    public function invalidIdProvider(): array
    {
        return [
            'negative int' => [-1],
            'negative string' => ['-1'],
            'empty string' => [''],
            'float' => [1.5],
            'float string' => ['1.5'],
            'text' => ['abc'],
            'digits with text' => ['1a'],
            'padded string' => [' 1'],
            'trailing newline' => ["1\n"],
            'too big for int' => ['99999999999999999999'],
            'null' => [null],
            'bool' => [true],
            'array' => [[]],
        ];
    }

    public function testMissingTableIdIsRejected(): void
    {
        $this->expectException(InvalidConfigurationException::class);

        (new Processor())->processConfiguration(
            new ConfigDefinition(),
            [['data_dir' => '/data', 'tables' => [['title' => 'x']]]],
        );
    }

    /**
     * @param mixed $id
     */
    private function process($id): array
    {
        return (new Processor())->processConfiguration(
            new ConfigDefinition(),
            [['data_dir' => '/data', 'tables' => [['id' => $id]]]],
        );
    }
}
