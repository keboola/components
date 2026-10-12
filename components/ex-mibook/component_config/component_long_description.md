The component uses the Traveltek Travelfusion Direct Connect XML API (MiBook) to provide information about bookings.

The component uses the "getbookings" method to get booking IDs for a specific time frame and saves them in the "bookings" output table.

Then, it calls the API with the "getportfolio" method to gather details for each booking ID from the previous step, storing this information in four portfolio tables.