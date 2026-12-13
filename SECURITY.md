# Security policy

## Reporting a vulnerability

Please don't open a public issue for a security problem. Report it
privately through GitHub instead:

1. Go to the repository's **Security** tab.
2. Choose **Report a vulnerability**.
3. Describe the problem, how to reproduce it, and what it exposes.

Only I and GitHub see the report. I'll reply in the advisory, work on a
fix there, and credit you when it's published, unless you ask me not to.

## What counts

Rapid MMM is a local MCP server that reads model exports and writes files
only where it's told to. Reports I most want:

- a tool that reads or writes outside the folders it was given;
- a crafted export, registry record or config that runs code or
  escapes its folder;
- anything that sends data off the machine.

## Supported versions

Fixes go into the latest release only.
