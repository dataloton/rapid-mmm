"""The setup wizard: a page on the user's own computer
(docs/design/setup_wizard.md).

- ``door``: the local server, and every rule on who may talk to it.
- ``uploads``: where a file chosen in the page is kept.
- ``page/``: the page itself.

Nothing is computed here. A fact or a decision the page needs belongs to the
command that already owns it (``init``, ``check``, ``doctor``), and the
wizard calls that command's function. Standard library only.
"""
