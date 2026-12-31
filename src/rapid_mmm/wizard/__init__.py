"""The setup wizard: a page on the user's own computer
(docs/design/setup_wizard.md).

- ``door``: the local server, and every rule on who may talk to it.
- ``profile``: the answers about the person, kept in their user folder.
- ``uploads``: where a file chosen in the page is kept.
- ``data``: what the file's columns hold, and what their names suggest.
- ``jobs``: the slow steps, which run while the page waits.
- ``findings``: what the data check found, as sentences the page has.
- ``results``: the models fitted so far, the commands and the dashboards.
- ``page/``: the page itself.

Nothing is computed here. A fact or a decision the page needs belongs to the
command that already owns it (``init``, ``check``, ``doctor``), and the
wizard calls that command's function. Standard library only.
"""
