Simple processor decompressing archives in the `data/in/files` and storing results in `data/out/files`.
It combines functionality of the old `keboola.processor-decompress` and `kds-team.processor-unzip`.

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
- .deflate
- .zlib
- .snappy

**Table of contents:**

[TOC]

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
### Parameters
- **extract_to_folder** - boolean to indicate if zipped folders should be extracted to folders within `data/out/files`
  or if files within the zipped folder should be added directly to the `data/out/files`. Default is True
- **graceful** - If the processor encounters unsupported file format or corupted file, it's run will end with an error. Using this boolean parameter you can disable this behaviour and then the processor just logs a warning.
- **compression_type** - By default, the processor try to determine the format using autodetection of the file extension. With this parameter you can specify what file format will the processor be working with, which is useful, when the input files don't have file extension.
- **zlib_window_size** - int for determining of wbits value for decompression of zlib/deflate files.
Default is 15 for zlib and -15 deflate.
- **password_7z** - string with password for 7z archives. Default is None
- **remove_ext** - when extract_to_folder is true, by this parameter you can select if the file extesion
 will be part of the folder name in the output (e.g. `data/in/files/input.zip` will be in output `data/out/files/input/...`). By default the processor leave the extension as part of the output folder name.
