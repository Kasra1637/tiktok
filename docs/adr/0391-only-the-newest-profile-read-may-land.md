# 0391. Only the newest profile read may land

**Status:** Accepted

The Assets list and the App Profile page adopted whichever profile read
finished last, not the one for the app the founder was looking at. Switching
apps quickly, or opening the page and picking another app before the opening
read returned, could leave the previous app's assets or facts on screen.

Each read now carries a sequence number, and only the newest one may set the
list, the form, the remembered app, the error or the loading state. An answer
for an app the founder has left is dropped, including its error. Opening the
blank new-app state moves the sequence on, so a pending read for the open app
can no longer land into the blank form. A pick on the App Profile page owns
the loading state for its own read.
