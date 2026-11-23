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

    // A later change is the only one CDC retention keeps: the change above and the mapping rows up to
    // it are gone. Mapping the stored time forward then lands exactly on @min_lsn, so a plain bound
    // check cannot tell this gap from an idle period and would silently skip the first change.
    $connection->exec('UPDATE [cdc_test_table] SET [someInteger] = 20 WHERE [_Weir%d I-D] = 2');
    $manager->waitForCdcChanges('dbo_cdc_test_table', 4);
    $manager->removeCdcHistoryBeforeLastChange('dbo_cdc_test_table');
    $manager->assertNoMappingAtOrBefore($lastFetchedTime);

    (new Filesystem())->dumpFile(
        $test->testTempDir . '/in/state.json',
        (string) json_encode(['lastFetchedTime' => $lastFetchedTime]),
    );
};
