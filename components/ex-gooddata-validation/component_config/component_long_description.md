# GoodData Validation Extractor

The component allows to download validation report from GoodData project. The validation may take several minutes.

## Configuration

A sample of the configuration can be found in the [component's repository](https://github.com/keboola/components/tree/main/components/ex-gooddata-validation/component_config/sample-config).

### Parameters

The component accepts following parameters:

- login - login to GoodData, must have admin privileges,
- password - password associated with login,
- project ID - GoodData project ID,
- metrics - a list of validation metrics,
- custom domain (opt.) - if whitelabelled domain is used, specify it.