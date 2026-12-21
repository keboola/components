This component provides additional, detailed data about locations specified by their coordinates, addreses and names. 

*For example, by querying for The White House, you will obtain its latitude and longitude (38.897676, -77.03653) and its address (1600 Pennsylvania Avenue Northwest, Washington, US).*

![Table screenshot](https://d3iz2gfan5zufq.cloudfront.net/images/components-desc/keboola.ag-geocoding-3.png)

To configure the extractor, you need to have

- a table with your data (either one column with textual information about the locations, or two columns with latitude and longitude), and 
- an account and API key (if required by your chosen provider).

Supported providers: 

- API key required: [Google Maps](https://developers.google.com/maps/documentation/geocoding/intro), [Google Maps Business](https://developers.google.com/maps/premium/faq#getting_started), [Bing Maps](https://msdn.microsoft.com/en-us/library/ff701733.aspx), [MapQuest](https://www.mapquestapi.com/geocoding/), [TomTom](http://www.programmableweb.com/api/tomtom-geocoding), and [OpenCage](https://geocoder.opencagedata.com/) 
- No API key needed: [Yandex](https://tech.yandex.com/maps/doc/geocoder/desc/concepts/About-docpage/) and [OpenStreetMap](http://wiki.openstreetmap.org/wiki/Nominatim)

Usage limits and the result data may differ between various providers.
