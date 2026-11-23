<?php

declare(strict_types=1);

use Keboola\DbExtractor\FunctionalTests\DatabaseManager;
use Keboola\DbExtractor\FunctionalTests\DatadirTest;
use Symfony\Component\Filesystem\Filesystem;

return function (DatadirTest $test): void {
    $connection = $test->getConnection();
    $manager = new DatabaseManager($connection);
    $manager->resetCdcOnDatabase();

    $manager->createAITable('cdc_test_table');
    $manager->addAIConstraint('cdc_test_table');
    $manager->generateAIRows('cdc_test_table');
    $manager->enableCdcOnTable('cdc_test_table');

    // The previous run ended right after this change, so its state is the time of this mapping row
    $connection->exec('UPDATE [cdc_test_table] SET [someInteger] = 10 WHERE [_Weir%d I-D] = 1');
    $manager->waitForCdcChanges('dbo_cdc_test_table', 2);
    $lastFetchedTime = $manager->getLastMappedTime();

    // The change window becomes unreadable (new capture instance) and a row is deleted at the source
    // in the meantime. The output table is loaded incrementally, so a full-load fallback merged by
    // primary key would leave that row in place and the run would then move the state past the
    // deletion. The fallback must refuse with an explicit error instead.
    $manager->disableCdcOnTable('cdc_test_table');
    $manager->enableCdcOnTable('cdc_test_table');
    $connection->exec('DELETE FROM [cdc_test_table] WHERE [_Weir%d I-D] = 3');
    $connection->exec('UPDATE [cdc_test_table] SET [someInteger] = 20 WHERE [_Weir%d I-D] = 2');
    $manager->waitForCdcChanges('dbo_cdc_test_table', 3);

    (new Filesystem())->dumpFile(
        $test->testTempDir . '/in/state.json',
        (string) json_encode(['lastFetchedTime' => $lastFetchedTime]),
    );
};
