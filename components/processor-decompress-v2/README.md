# Decompress Processor V2

Simple processor decompressing files in the `data/in/files` and storing results in `data/out/files`. It combines logic of two older processors `keboola.processor-decompress` and `kds-team.processor-unzip`.

### Supported file formats:
- .7z
- .tar.bz2
- .tbz2
- .gz
- .tar.gz
- .tgz
- .tar
- .tar.xz
- .txz
- .zip
- .zlib


# Configuration

### Sample configuration

```json
{
    "definition": {
        "component": "keboola.processor-decompress-v2"
    },
    "parameters": {
        // parameters are described below
    }
}
```

- **extract_to_folder** - boolean to indicate if zipped folders should be extracted to folders within `data/out/files`
  or if files within the zipped folder should be added directly to the `data/out/files`. Default is True
- **graceful** - If the processor encounters unsupported file format or corupted file, it's run will end with an error. Using this boolean parameter you can disable this behaviour and then the processor just logs a warning.
- **compression_type** - By default, the processor try to determine the format using autodetection of the file extension. With this parameter you can specify what file format will the processor be working with, which is useful, when the input files don't have file extension.
- **zlib_window_size** - int for determining of wbits value for decompression of zlib/deflate files.
Default is 15 for zlib and -15 for deflate.
- **password_7z** - string with password for 7z archives. Default is None
- **remove_extension** - when `extract_to_folder` is true, by this parameter you can select if the file extesion
 will be part of the folder name in the output (e.g. `data/in/files/input.zip` will be in output `data/out/files/input/...`). Otherwise the processor leave the extension as part of the output folder name `data/out/files/input.zip/...`.

The processor can run without parameters as well thanks to default values.

## Development

If required, change local data folder (the `CUSTOM_FOLDER` placeholder) path to your custom path in the docker-compose file:

```yaml
    volumes:
      - ./:/code
      - ./CUSTOM_FOLDER:/data
```

Clone this repository, init the workspace and run the component with following command:

```
git clone repo_path my-new-component
cd my-new-component
docker-compose build
docker-compose run --rm dev
```

Run the test suite and lint check using this command:

```
docker-compose run --rm test
```

# Integration

For information about deployment and integration with KBC, please refer to the [deployment section of developers documentation](https://developers.keboola.com/extend/component/deployment/)
