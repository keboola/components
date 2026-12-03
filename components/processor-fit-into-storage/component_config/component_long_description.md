Takes all files (or sliced tables) in /data/in/tables and /data/in/files, wraps the entire file into a CSV.
The result files are in /data/out/tables or /data/out/files depending on where the source was. 
Manifests (if present) are copied without any change. Sliced files are supported. The processor is useful for
importing non-csv text (e.g. JSONs) files for later processing. The output CSV file will contain the columns:
`contents`, `file`, `index`.
