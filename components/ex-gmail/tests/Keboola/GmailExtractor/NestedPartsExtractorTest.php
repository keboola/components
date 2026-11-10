<?php

namespace Keboola\GmailExtractor;

use Symfony\Component\Filesystem\Filesystem;

class NestedPartsExtractorTest extends MailboxTestCase
{
    /** Seed email 2 of tests/vcr-seed.md: text and an attachment, so the text parts are nested */
    const SEED_SUBJECT = 'kbc-vcr-seed-nested';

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
        $query = $this->seedQuery(self::SEED_SUBJECT);

        $extractor = new Extractor($this->createGmailService(), $outputFiles);
        $extractor->extract([
            new Query($query, self::SEED_HEADERS)
        ]);

        $this->assertSeedOutput($outputFiles, $query, self::SEED_SUBJECT, true);
        $this->assertOutputMatchesFixtures($path, [
            $outputFiles->getMessagesFile()->getFilename(),
            $outputFiles->getHeadersFile()->getFilename(),
            $outputFiles->getPartsFile()->getFilename(),
            $outputFiles->getQueriesFile()->getFilename(),
        ]);
    }
}
