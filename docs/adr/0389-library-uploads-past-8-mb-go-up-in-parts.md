# 0389. Library uploads past 8 MB go up in parts

**Status:** Accepted

The host answers any single HTTP/1 request over 32 MiB with a 413 before the
application runs, so a long screen recording can never reach the library in
one request. The editor's export save already avoided this by sending parts;
library uploads did not, and the Assets page's new video seat (Dec 3 2026)
failed for any file past that line.

A file of 8 MB or less keeps the exact single-request upload it always had.
Past that, the browser sends parts under one upload id
(`POST /assets/uploads/{id}/parts`) and finishes with
`POST /assets/uploads/{id}/complete`. Parts may arrive in any order, each is
capped at 8 MB, the joined file is capped at 200 MB, and the upload id belongs
to the account that staged it. The complete call joins the parts on disk and
then takes the same store path as a single-request upload: one duration probe,
one face count, one row, one durable copy. Nothing on the parts path is read
whole into memory. Staged parts are swept after a day.

The Assets page states the 200 MB cap beside the rights line and refuses a
larger file before any request.
