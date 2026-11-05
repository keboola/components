<?php

declare(strict_types=1);

namespace CosmosDbExtractor\Extractor;

use CosmosDbExtractor\Configuration\Config;
use CosmosDbExtractor\Configuration\ConfigDefinition;
use CosmosDbExtractor\Exception\ApplicationException;
use CosmosDbExtractor\Exception\ProcessException;
use CosmosDbExtractor\Exception\UserException;
use CosmosDbExtractor\Extractor\CsvWriter\ICsvWriter;
use CosmosDbExtractor\Extractor\CsvWriter\MappingCsvWriter;
use CosmosDbExtractor\Extractor\CsvWriter\RawCsvWriter;
use Keboola\Component\Manifest\ManifestManager;
use Psr\Log\LoggerInterface;
use React\EventLoop\Factory as EventLoopFactory;
use React\EventLoop\LoopInterface;
use Throwable;
use UnexpectedValueException;

class Extractor
{
    public const int LOG_PROGRESS_SECONDS = 30;

    private LoggerInterface $logger;

    private string $dataDir;

    private Config $config;

    private LoopInterface  $loop;

    private ProcessFactory $processFactory;

    private QueryFactory $queryFactory;

    /**
     * @phpcsSuppress SlevomatCodingStandard.TypeHints.PropertyTypeHint.MissingTraversableTypeHintSpecification
     */
    private array $inputState;

    private int $processed;

    /**
     * @phpcsSuppress SlevomatCodingStandard.TypeHints.ParameterTypeHint.MissingTraversableTypeHintSpecification
     */
    public function __construct(LoggerInterface $logger, string $dataDir, Config $config, array $inputState)
    {
        $this->logger = $logger;
        $this->dataDir = $dataDir;
        $this->config = $config;
        $this->inputState = $inputState;
        $this->loop = EventLoopFactory::create();
        $this->processFactory = new ProcessFactory($this->logger, $this->loop);
        $this->queryFactory = new QueryFactory($this->config, $inputState);
    }

    public function testConnection(): void
    {
        // Register a new NodeJs process to event loop.
        $process = $this->createNodeJsProcess('testConnection.js', $this->getTestConnectionEnv());

        // On sync actions are logged only errors (no info/warning messages)
        // ... because on sync action success -> JSON output is expected.
        // So we need to capture STDERR and wrap it in an exception on process failure.
        $stderr = '';
        $process->getStderr()->on('data', function (string $chunk) use (&$stderr): void {
            $stderr .= $chunk;
        });

        // Convert process failure to User/Application exception
        $process
            ->getPromise()
            ->done(null, function (Throwable $e) use (&$stderr): void {
                $msg = trim($stderr ?: $e->getMessage());
                if ($e instanceof ProcessException && $e->getExitCode() === 1) {
                    throw new UserException($msg, $e->getCode(), $e);
                } else {
                    throw new ApplicationException($msg, $e->getCode(), $e);
                }
            });

        // Start event loop
        $this->loop->run();
    }

    public function extract(): void
    {
        $csvWriter = $this->createCsvWriter();

        // Log config row name
        if ($this->config->hasConfigRowName()) {
            $this->logger->info(sprintf('Exporting "%s" ...', $this->config->getConfigRowName()));
        }

        // Register a new NodeJs process to event loop.
        // STDOUT output is logged as info message, and STDERR as warning.
        // If the process fails, a ProcessException is thrown.
        // See ProcessFactory for more info.
        $process = $this->createNodeJsProcess('extract.js', $this->getExtractEnv());

        // JSON documents separated by delimiter (see JsonDecoder) are asynchronously read and decoded
        // from the process output (on the separated file descriptor) and converted to CSV.
        $this->processed = 0;
        $decoder = new JsonDecoder();
        $decoder->processStream($process->getJsonStream(), function (object $item) use ($csvWriter): void {
            $this->writeToCsv($item, $csvWriter);
            $this->processed++;
        });

        // Throw an exception on process failure
        $process
            ->getPromise()
            ->done(null, function (Throwable $e): void {
                if ($e instanceof ProcessException && $e->getExitCode() === 1) {
                    throw new UserException('Export failed.', $e->getCode(), $e);
                } else {
                    throw new ApplicationException($e->getMessage(), $e->getCode(), $e);
                }
            });

        // Log progress
        $this->loop->addPeriodicTimer(self::LOG_PROGRESS_SECONDS, function (): void {
            $this->logger->info(sprintf(
                '"%s" items processed.',
                number_format($this->processed, 0, '.', ' '),
            ));
        });

        // Start event loop
        $this->loop->run();

        // All items wrote, finalize
        $csvWriter->finalize();

        // Write last state incremental fetching
        if ($this->config->hasIncrementalFetchingKey()) {
            $csvWriter->writeLastState($this->inputState);
        }
    }

    protected function writeToCsv(object $item, ICsvWriter $csvWriter): void
    {
        $csvWriter->writeItem($item);
    }

    /**
     * @return array<string,mixed>
     */
    protected function getTestConnectionEnv(): array
    {
        return array_merge($this->getProxyEnv(), [
            'JSON_DELIMITER' => json_encode(JsonDecoder::DELIMITER),
            'ENDPOINT' => $this->config->getEndpoint(),
            'KEY' => $this->config->getKey(),
            'DATABASE_ID' => $this->config->getDatabaseId(),
        ]);
    }

    /**
     * The NodeJs process gets only the variables listed here. The proxy and its CA are passed on together, or not
     * at all, so the test recording proxy works and nothing else changes when they are not both set.
     *
     * @return array<string,string>
     */
    protected function getProxyEnv(): array
    {
        $env = [];
        foreach (['HTTPS_PROXY', 'NODE_EXTRA_CA_CERTS'] as $name) {
            $value = getenv($name);
            if ($value === false || $value === '') {
                return [];
            }
            $env[$name] = $value;
        }
        return $env;
    }

    /**
     * @return array<string,mixed>
     */
    protected function getExtractEnv(): array
    {
        return array_merge($this->getTestConnectionEnv(), [
            'CONTAINER_ID' => $this->config->getContainerId(),
            'QUERY' => $this->queryFactory->create(),
            'MAX_TRIES' => $this->config->getMaxTries(),
        ]);
    }

    /**
     * @param array<string,mixed> $env
     */
    protected function createNodeJsProcess(string $script, array $env): ProcessWrapper
    {
        return $this->processFactory->create(sprintf('node %s/NodeJs/%s', __DIR__, $script), $env);
    }

    protected function createCsvWriter(): ICsvWriter
    {
        $manifestManager = new ManifestManager($this->dataDir);
        switch ($this->config->getMode()) {
            case ConfigDefinition::MODE_RAW:
                return new RawCsvWriter($this->dataDir, $this->config, $manifestManager);
            case ConfigDefinition::MODE_MAPPING:
                return new MappingCsvWriter($this->dataDir, $this->config, $manifestManager);
        }

        throw new UnexpectedValueException(sprintf('Unexpected mode "%s".', $this->config->getMode()));
    }
}
