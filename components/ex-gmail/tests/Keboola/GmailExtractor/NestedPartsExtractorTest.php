<?php

namespace Keboola\GmailExtractor;

use Symfony\Component\Filesystem\Filesystem;

class NestedPartsExtractorTest extends MailboxTestCase
{
    /** @var Filesystem */
    private $fs;

    private $path = '/tmp/extractor-nested-parts';

    protected function setUp()
    {
        $this->fs = new Filesystem;
        $this->fs->remove($this->path);
        $this->fs->mkdir($this->path);
    }

    protected function tearDown()
    {
        $this->fs->remove($this->path);
    }

    public function testExtract()
    {
        $path = $this->path;
        $outputFiles = new OutputFiles($path);

        $client = new \Google_Client;
        $client->setApplicationName('Keboola Gmail Extractor (dev)');
        $client->setScopes(\Google_Service_Gmail::GMAIL_READONLY);
        $client->setClientId(getenv('ENV_GMAIL_EXTRACTOR_APP_KEY'));
        $client->setClientSecret(getenv('ENV_GMAIL_EXTRACTOR_APP_SECRET'));
        $client->setAccessType('offline');
        $client->setAccessToken(getenv('ENV_GMAIL_EXTRACTOR_ACCESS_TOKEN_JSON'));
        if ($client->isAccessTokenExpired()) {
            $client->refreshToken($client->getRefreshToken());
        }

        $extractor = new Extractor(new \Google_Service_Gmail($client), $outputFiles);
        $extractor->extract([
            new Query('subject:email with nested parts', [
                'To',
                'Subject',
                'Date',
            ])
        ]);

        $messagesFileName = $outputFiles->getMessagesFile()->getFilename();
        $headersFileName = $outputFiles->getHeadersFile()->getFilename();
        $partsFileName = $outputFiles->getPartsFile()->getFilename();
        $queriesFileName = $outputFiles->getQueriesFile()->getFilename();

        $this->assertOutputMatchesFixtures($path, [
            $messagesFileName,
            $headersFileName,
            $partsFileName,
            $queriesFileName,
        ]);
    }
}
