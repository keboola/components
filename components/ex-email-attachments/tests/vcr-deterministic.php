<?php
// Recording proxy only (VCR_CONTROL_URL set, record and replay): the component and the tests name S3 keys,
// DynamoDB items and email addresses with uniqid() and rand(), and these values go into request URLs and bodies.
// PHP resolves an unqualified function call to a function of the current namespace first, so the functions below
// replace the built-ins in exactly these namespaces with a sequence that restarts in every test (AbstractTest).
// A replay then sends the same requests as the recording. Live runs keep the PHP built-ins.

namespace Keboola\ExEmailAttachments\Tests\Vcr {

    final class Sequence
    {
        /** @var int */
        private static $next = 0;

        public static function reset()
        {
            self::$next = 0;
        }

        public static function uniqid(string $prefix): string
        {
            self::$next++;
            return $prefix . sprintf('vcr%010d', self::$next);
        }
    }
}

namespace Keboola\ExEmailAttachments\Action {

    if (getenv('VCR_CONTROL_URL')) {
        function uniqid(string $prefix = '', bool $moreEntropy = false): string
        {
            return \Keboola\ExEmailAttachments\Tests\Vcr\Sequence::uniqid($prefix);
        }
    }
}

namespace Keboola\ExEmailAttachments\Tests\Functional {

    if (getenv('VCR_CONTROL_URL')) {
        function uniqid(string $prefix = '', bool $moreEntropy = false): string
        {
            return \Keboola\ExEmailAttachments\Tests\Vcr\Sequence::uniqid($prefix);
        }

        function rand(int $min = 0, int $max = PHP_INT_MAX): int
        {
            return $min;
        }
    }
}
