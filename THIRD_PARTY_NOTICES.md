# Third-party notices

Rapid MMM is released under the licence in [LICENSE](LICENSE). It ships
the following third-party files, each under its own licence.

## Inter typeface

- **Files:** `src/rapid_mmm/report/fonts/*.ttf`. These are six weights of
  Inter and Inter Display, used by the client report.
- **Source:** the official v4.1 release, `Inter-4.1.zip`, from
  https://github.com/rsms/inter. `scripts/vendor_inter.py` extracts the
  files and checks the zip's sha256. The checksum of each file is in
  `src/rapid_mmm/report/fonts/SHA256SUMS`.
- **Copyright:** © 2016 The Inter Project Authors.
- **Licence:** SIL Open Font License 1.1. The full text is in
  [`src/rapid_mmm/report/fonts/OFL.txt`](src/rapid_mmm/report/fonts/OFL.txt),
  next to the fonts, and is installed with the package.

The client report's HTML embeds subsets of these fonts, and its PDF embeds
them. The OFL allows this.
