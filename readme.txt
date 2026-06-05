Purpose
-------
Python utilities and batch helpers to download court causelist / e-court style listings, with logging, captcha helper scripts, and archived downloads.

How to use
----------
1. Install Python dependencies as required by the scripts you run (see imports at the top of causelist_downloader.py and related files).
2. Use download_court9.bat for a one-click Windows run, or run python causelist_downloader.py (and manual_download_helper.py when the site needs a manual step).
3. Check the logs and downloads folders for output; page_source.html is typically debugging capture from a browser session.
4. Respect court website terms of service and rate limits; these tools are for personal or authorized legal workflows only.
