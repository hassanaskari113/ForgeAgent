# InvoiceBot

InvoiceBot is a small Python service that reads PDF invoices from a folder, extracts the vendor name, date and total amount, and stores the results in a SQLite database.

## How it works

The watcher in `watcher.py` checks the inbox folder every 30 seconds. Each new PDF is passed to the parser, which uses regular expressions to find the vendor, the invoice date and the total. If a field cannot be found, the invoice is moved to a review folder instead of being stored.

Parsed invoices are written to a SQLite database. Each invoice is stored once; a file with the same hash is skipped, so re-dropping a PDF never creates a duplicate row.

## Configuration

Settings live in `config.py`. The inbox path, the polling interval and the database file name can be changed there. The default currency is USD.

## Known limitations

InvoiceBot cannot read scanned images, only PDFs that contain real text. Invoices in languages other than English are not supported yet. There is no web interface; results are read directly from the database.