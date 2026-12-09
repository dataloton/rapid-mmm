"""Experiment analysis methods, each run in its own Python process.

``python -m rapid_mmm.methods.pyfixest_did --input in.json --output out.json``
(and ``causalpy_sc``). They import their library only when run, so the
server never does; see analysis.py for the input and output formats.
"""
