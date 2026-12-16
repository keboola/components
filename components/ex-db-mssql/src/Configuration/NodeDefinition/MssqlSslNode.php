<?php

declare(strict_types=1);

namespace Keboola\DbExtractor\Configuration\NodeDefinition;

use Keboola\DbExtractorConfig\Configuration\NodeDefinition\SslNode;
use Symfony\Component\Config\Definition\Builder\NodeBuilder;

class MssqlSslNode extends SslNode
{
    public function init(NodeBuilder $nodeBuilder): void
    {
        parent::init($nodeBuilder);
        $nodeBuilder->booleanNode('strict')->defaultFalse();
        $nodeBuilder->scalarNode('hostNameInCertificate');
    }

    protected function addCertAndKeyNode(NodeBuilder $nodeBuilder): void
    {
        // not supported
    }

    protected function addCipherNode(NodeBuilder $nodeBuilder): void
    {
        // not supported
    }
}
