# Automated test warning review

The completed suite refreshed suite reports 209 passing tests and 14 warnings. The
warnings are all `PyparsingDeprecationWarning` emitted while Matplotlib 3.9.2
parses fonts/math text using PyParsing 3.3.3. Counts are one `oneOf`, six
`parseString`, six `resetCache`, and one `enablePackrat` warning. The call sites
are in Matplotlib's `_fontconfig_pattern.py` and `_mathtext.py`; they are not
project test assertions or numerical warnings.

No project code suppresses these warnings. Keep the warning evidence in the
full test log and revisit after a compatible Matplotlib/PyParsing update. The
environment is pinned for reproducibility, so changing versions solely to
silence these warnings is not justified without retesting plots and reports.

Evidence: `outputs/final-research/smoke-final-refresh-20261211/test-suite.log`.
