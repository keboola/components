'use strict';

import { HttpsProxyAgent } from 'https-proxy-agent';

// @azure/cosmos builds its own https.Agent and ignores HTTPS_PROXY; its documented `agent` option is the only way
// through a proxy. The PHP part passes HTTPS_PROXY on only when the test recording proxy is configured.
export default function clientOptions() {
  const proxy = process.env.HTTPS_PROXY;
  return proxy ? { agent: new HttpsProxyAgent(proxy) } : {};
}
