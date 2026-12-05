# Security model of Linux Toolkit 2.0

To report a problem see [`../SECURITY.md`](../SECURITY.md).

* The application runs as the user and refuses to run as root. Administrator steps go through `pkexec` (or `sudo -n`);
  no password is seen or stored.
* Nothing changes without a plan shown on screen and an explicit confirmation. Nothing is installed at start-up.
* Provider commands are argument lists. Package names and references are validated; nothing starting with `-` is accepted.
* The catalog is validated against a JSON Schema and cannot contain commands, only names and the ids of built-in recipes.
* Recipes are the v1 ones: publisher repositories with pinned key fingerprints, releases with checked SHA-256.
* Child processes get no stdin and a cleaned environment (no `LD_PRELOAD`, `PYTHONPATH`, ...). User steps have time limits
  and can be cancelled. A running administrator step is never killed half way.
* Commands and output are kept in a local history (`~/.local/state/linux-toolkit`, folder mode 0700).

## Known weaknesses

* Release recipes: the file is verified as the user and then installed as root from the user's cache; a malicious process
  already running as that user could replace it in between.
* Discord publishes no checksum: only HTTPS protects that download. Brave's recipe runs the publisher's script as
  administrator; the exact text is shown first.
* Some package installs run publisher maintainer scripts as root, as with any package manager.
