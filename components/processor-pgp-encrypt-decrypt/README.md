PGP Encrypt/Decrypt Processor
=============

This processor enables you to encrypt and decrypt files using PGP.

**Table of contents:**

[TOC]

Prerequisites
=============

You need a PGP private key, public key, and a passphrase.

Configuration
=============

#private_key
-------
Required (for decrypt) : A PGP private key **encoded in base64**

#public_key
-------
Required (for encrypt)   : A PGP public key **encoded in base64**

#passphrase
-------
Required  (for decrypt) : PGP passphrase

direction
-------
Required : direction of encryption 'encrypt' or 'decrypt'

source
-------
Optional : source of file to encrypt, either 'tables' or 'files'. Default for 'encrypt' direction is 'tables'. Default
for 'decrypt' direction is 'files'.

destination
-------
Optional : destination of encrypted/decrypted files, either 'tables' or 'files'. Default for 'encrypt' direction is '
files'. Default for 'decrypt' direction is 'tables'.

name
-------
Optional : name of file to encrypt. Default None : all files encrypted/decrypted

pattern
-------
Optional : regex pattern of file to encrypt. Default None : all files encrypted/decrypted

Sample Configurations
=============
Encryption
```json
"parameters": {
"#public_key": "LS0tLS1CRUdJTiBQR1AgUFVCTElDIEtFWSBCTE9DSy0tLS0tClZlcnNpb246IEtleWJhc2UgT3BlblBHUCB2Mi4wLjc2CkNvbW1lbnQ6IGh0dHBzOi8va2V5YmFzZS5pby9jcnlwdG8KCnhzQk5CR0xoTXU4QkNBQ1kyTWxsS2dpQkN2dW1VRlk0WEk4RG8yejBhLzBaVnlFL1VNczZ3cWt4eXphN3NHSlAKTHFPVTVYcWtWUG9qcEdKRlpNYURwdUJWNCtZM2txeWZJUmNBdUNlSGZNTks5ejBmTm0weG9rVnoyMHlXcE4zRApGWTRaRjhWVXFSZzdRZHE1MkVtQVVMUjZGTzlVblVrRmZCNnVPbHZPU1phTVJ6SEt3UUNlaENRcTNhYkM2TVZzCk96bE50V0hOcXFuK0Irekg2dnFBWGtIU0RBQ2ZLTjQzUHhkam1DS3RWcENKNWNTSU5aNHV5d0hhRUx2WVZqT24KYTBkWkIrZXhPV0kwMkwrc0JWN2NGT01LTVJlQ1hEYzN1b1A3TFplYUtMZEw4RERDb3haUnFwWXFMajR6ZGZiUgpCZTA0dEVTRzVPOFFDUytPaU9WY3hnWmdvSlA5N0lLbnloMExBQkVCQUFITkVrRmtjaUE4WVhOQVoyMWhhV3d1ClkyOXRQc0xBZWdRVEFRb0FKQVVDWXVFeTd3SWJMd01MQ1FjREZRb0lBaDRCQWhlQUF4WUNBUUlaQVFVSkFBQUEKQUFBS0NSRGtPdTZuOFBTckJTYy9CLzlyc3NMM0hnTDJLNjAzWlY0VW9zc1d1czhYU2xtaXBKcDU5bituWWJVVApkZzQveGYyU3k4b3Y2aFpBVkZRUG80Qy85dDBLQ0FvRVFDQVMzbVlCZmVKQzNHM3JjbzJ6cktCcXFNa3l5VUNOCll6SldVQmRtYm1zYkNjVjA3U0Eya3FWU25oRVd3QnpYYVZzRDdUcCtBUXNxSTBwZTgrU1RVa04zM0JNM241Y3cKYjNMcStnR1Y3aVNMeTF0TXB5WlpnVzhpajFGWENiU0orZDFYSHB2b1FzMWwvbWZyN1c1TUFpNERzQ2pyWlRhbwpWVm81UTNNNXNEYTgydzNSSkVBckxFN2M1dWVQNm9meW0wRDFybVBkcUF6L3lwelI3VnI1dVFCUGRqalhiZzZkClljRllTbTFxUUVMTHlXSERqTlVvVmNrc2E5YjVWYUk2TExMNk93L3FGa1VsenNCTkJHTGhNdThCQ0FET0l4Q1cKOHVmR1ZHWWQrTjlLcUxlbC9rS05OZHovTmdFRTlVSG9aSEMyVEJTMWgrK1daUFcxRDl3QjdZdTR6eW9jTkJaTApERGZmSXVsSHEvNHpxcU43eHo4R3grK2IrdVNwNERDaGRkZkpwcVUxRTVrajVJSEJwT1UrUTY0eFVPWjJ4SzR2ClI5Y1ZCUUlHSklWZW5YYWRpS2JkZWpGL3ZvbnA0aCsrUVlBbkcrWGlHVFNkVEpmelVCNk5ZQ2wycFhwSERZSXQKMUZ4MUdlSTZ3WVBNVmVKbEl1YUwyMFZsa1JhZFZHMlJhVXRJK3UwczB4Q3FZUjJ0alFVMmpsUUZwUmtPR2txUwppRjNYWVczZ1o5bUNLMXRDWEdvYjRRakxPMkN5ZUxJUm1oZWx3UDQ1SThnMFlnOWZiRFJKS0MzdFVDQ3Rsb0tzCmlUbHc0M3hRbHZZU1k5cU5BQkVCQUFIQ3dZUUVHQUVLQUE4RkFtTGhNdThGQ1FBQUFBQUNHeTRCS1FrUTVEcnUKcC9EMHF3WEFYU0FFR1FFS0FBWUZBbUxoTXU4QUNna1FKd0wwM0hESVhMTmZkQWYvZnhFTjRGTFpIajBPTWc2cwpHMDk2Vnl4bFN1WEk5aWM0cEI4UnRHMmtMa3FqQUhEVWpjSDREVW5mTzdiK3BhZ0dpQ2NJOFpDSXVxMVdoMWZmCk5pdjJHOW5WN1dsdWZtMjBGVVVRWmtMczVtcUNCYzgxMVhXUk9YWUg5VURNUUNZYmdoY3ZnalBjbnlEeTJYelMKQkxzT3BYdFZwTjBNb3dQVXZzWTlTYkFDSytaNmZ1eGJjbXVsbjFkYjlBV1REdkdMYkZWSkUraDNYb0FIb2hlTgpnSWhhQ21Ya0ZiSjJqUHpBeng2WjNKdGswRVF3S0l4bFFMaU1mK1Z4eGNPZis5UnozUUZtN0FvbXFFVjRQNmowClBNLzJ0SUpnNytwLzBoTmxoaGlFVnZwdzFKK3N4VjRMWFBnTmdQQW94LzBUb05YS2tVdVFHUzZWQlVIRnJoSFoKUFhDeDR4cGVCLzlIWjBhbXNQVUlGS2JZZDJlWFBldFhNdjQzNkVHbmhCREFpTXljNmI3ZFJOUW9JMmREeTRtTQpiNkplSE1vbnRQcFBqcEJqYWZCZVJoS0psS0NkZ3dKSTNhNW9lcWlvRjJjamlLTk5xNTRZM3h4MmZ5SGdtK2JFCjlSVVVMTXh6K01QWm5ubjBKRXdIWjRUdklkUW5icDVEbExOQlYxZnRPRGJFL1pMajFSSjlBTlRJaUxoZHZBbmUKLzhMSHh1VUI2S2xna1lRdjlQWnFBVEVFZVdTU1NsNXZqMFhENHhOUUpIK1IwOGpKZDgxa3pjTVlXci8zWm52VAphNWlXYnQ3RFlyM2pOb05CUXpqY2Uva3dEdmZ3YTZnaTRPcksrcU1YTUhzQ3RxdDZsQ3JZbm5lM3JPS25ieGVVCnY5ZUtGdStNa21kWTg4SXFoakdkS1dkRk5ja3R4SC9henNCTkJHTGhNdThCQ0FDZkpxWXNuR2piaHNWdzNjUVMKUVYvNUdmbnM1NXNIWWpBRVBHVHcrbk1CNHJZeGE5VExMelhKV0VVT1JVcGVPd0hBRWM2eWFtS1F6SVVoWW5aYQpLN2t0SjFYQUpwdXU0alZqRVJDTXhGYi9yaytwS0F6ajkrS0JzTm9GVWJNT3VBRTFBa1MwcTFXMVlRbkxraldjClQ3MkdJend1SEZlcnB6bmF2RFQrMTNCMm9ZZVd0V1llemNlc1g1SEZ3a3FUS1cvOTlCNWZCdkRzWFNKbFcwYnIKc1JSRDlnR29qcFh0T1MvV0lxQ0U1QTM5UTZUNW1SeWR1UytPYkVWWUtKSTNjZ3d3QkZsNzFQZFJ1R0xCd3NqOApsTzZqTW52N1psY2YrTWxGS0RJanRSaXd3cGtFcXNGUm1ZcUZaNXkrTm1VZTc0Q3FxL2p3NWFGTGliM1pvMGhPCng0QVpBQkVCQUFIQ3dZUUVHQUVLQUE4RkFtTGhNdThGQ1FBQUFBQUNHeTRCS1FrUTVEcnVwL0QwcXdYQVhTQUUKR1FFS0FBWUZBbUxoTXU4QUNna1F0UWE4QUFJZkdBL1Awd2YvZkY5d0lGNzh4bTkxR1VPOENHZUMyWXN2THo3RQpJRy9USXhPbEFySmhEa2tiU1cyWkxoZ2h6aXVvQS9saW14QkN3M3FLMTNEakwwZmI0V0U5QlE3V2dRU3ZFWmJKCng2alRwcXZIUGxEMDZUTHdWNCt4OEcrSi9UNHhRZGcxTGJjQ3hGai9naTM3aFhNN1VRSGFtYkhVVWhUWHdmVUkKTm9Fc3JrdnJsWlllZlBTcXVHcXJXVVlXMXNSV1pjcnJXaitUUGZrVGRzaWYrSGIvRkIvUktsSEJITXRDS245aApLTEd6eEFCUThGTVl0Y1NmSE03MWYwdjZIcWFvdXMyVW9hTzYxV0VDWExTN3paVGRLR1lRMXk2Qy9qN2tzWHhFCkRzOG5vRmpSYzE0WSs2V1RiQk5OaGxvcTQ0QUEzVWg4OTBPSmx4cE5OLzNxNVNrNWN6MW0wVGcxNWl5aENBQ1YKVmVtZUVCbUJNd0MvUTdzQWo3Nkk4WUMxMFJIY2FoWnpUT2RLcU9DYVRyL1BIYldIUVNaWUxlV2F5U0NycVNZLwpKT1JrbjdvTWdNcnhEOVg5ajFvdFVBL0t5dUFRM2cvTEFyVTBYSFUzWFEySjlZNmxlRXFES21ha29RRjN5K29KClpaNXl4NkR4Yk03bGdxNHp2ZlVBL1MvdG1mSDltN1dJd01BNmFReVVyWWZrVW5LRTRCZU5LNVJGYmF2QytCSkEKNU5ub2c0eC9iaUpoVnNHVnp0RDh4TlpsRVYwcXNsbHhTSnhRTm5zUTRYNm4reG5TOFFROEI5NStkVllmVkMwcQphaElNd0FHS0V5ZFdVTXlIMWxJZTFuaWtWNEhUUUdQSytJeDNJUmNXeFArM3V5Y2NybDk5WWVNc3htdzFKZTljCjJGMnZvQ2FGcEtOZkg2ZGpTUFlpCj0rQTFhCi0tLS0tRU5EIFBHUCBQVUJMSUMgS0VZIEJMT0NLLS0tLS0",
"direction": "encrypt"
}
```

Decryption
```json
"parameters": {
"#secret_key": "-----BEGIN PGP PRIVATE KEY BLOCK-----\nVersion: Keybase OpenPGP v1.0.0\nComment: https://keybase.io/crypto\n\nxxxxx\nxxxxxxx\nxxxxxxx\n-----END PGP PRIVATE KEY BLOCK-----\n",
"#passphrase": "passphrase",
"direction": "decrypt"
}
```

Use as processor:
```json
{
  "processors": {
    "after": [
      {
        "definition": {
          "component": "kds-team.processor-pgp-encrypt-decrypt"
        },
        "parameters": {
          "#private_key": "BASE64 Encoded private key",
          "#passphrase": "passphrase",
          "direction": "decrypt"
        }
      },
      {
        "definition": {
          "component": "keboola.processor-create-manifest"
        },
        "parameters": {
          "columns_from": "header"
        }
      },
       {
            "definition": {
                "component": "keboola.processor-skip-lines"
            },
            "parameters": {
                "lines": 1
            }
        }
    ]
  }
}
```

Development
=============

If required, change local data folder (the `CUSTOM_FOLDER` placeholder) path to your custom path in
the `docker-compose.yml` file:

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
    volumes:
      - ./:/code
      - ./CUSTOM_FOLDER:/data
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Clone this repository, init the workspace and run the component with following command:

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
cd components/processor-pgp-encrypt-decrypt   # in the keboola/components monorepo
docker-compose build
docker-compose run --rm dev
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Run the test suite and lint check using this command:

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
docker-compose run --rm test
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Integration
===========

For information about deployment and integration with KBC, please refer to the
[deployment section of developers documentation](https://developers.keboola.com/extend/component/deployment/)
