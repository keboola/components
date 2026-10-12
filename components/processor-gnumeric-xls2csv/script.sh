export $(dbus-launch)
echo "running the conversion"
ssconvert data/in/files/*.xls data/out/tables/output.csv
ssconvert data/in/files/*.xlsx data/out/tables/output.csv
echo "conversion completed"
