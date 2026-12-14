# Note, 2026-12-13: business D's TV slide

Slide 11 of `business_d.json` says Meridian sits apart on TV. That reading
comes from grades that pooled Meridian with hb and PyMC-Marketing. Meridian
was fitted on a preprocessed version of the data:

- one more region-week left out (0.05% of revenue);
- anomaly indicator columns and population added;
- awareness dropped.

Without Meridian, hb and PyMC-Marketing agree on TV. I haven't tested whether
the preprocessing causes the difference. Details are in
`data/business_d/note_2026-12-13_meridian_input.md`.

From v0.12 the slide's own data note says Meridian was fitted on a
preprocessed version.
