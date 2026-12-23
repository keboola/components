Tick the checkbox "I understand that the data source and some columns changed" (`confirm_new_source`) and save. Without it the job fails and loads nothing. Existing configurations must confirm once.

Each run loads the current snapshot of the public register from the Ministry of Justice open data (once per day) and the list of ICOs changed in ARES. The old parameter `ares_url` is ignored.
