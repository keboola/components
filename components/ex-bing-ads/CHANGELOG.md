# Changelog

## Unreleased

- Links in the Developer Portal texts lead to this folder in keboola/components instead of the archived old repo (the portal gets them without a release).

## 1.3.1

- The Microsoft Advertising developer token can come from the encrypted image parameter `#developer_token`; the image parameter `developer_token` is still read when `#developer_token` is not set (CFTL-1032).
- Catch-up: the folder now holds the code of the live tag 1.3.0 (moves from the retiring SOAP API to the REST API of Microsoft Advertising, CFTL-809). Version set to the live tag; nothing new is released.
- The folder now holds the code of keboola/component-bingads-ex (default branch, equal to the live 1.2.21). The
  earlier snapshot came from the old Bitbucket repo, at about 1.2.16.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
