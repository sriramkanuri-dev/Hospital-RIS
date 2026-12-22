"""Share the original runner and change only study registration, approved seeds and binary flags."""
from common import *
import difflib
B=D/'association'
src=D/'code/scenario.py'
base=src.read_text()
text=base.replace("    protocol=read(D/'protocol.json')", """    protocol=read(D/'protocol.json')
    assert sha(D/'protocol.json')=='cf0dac462d7a814cf787f53e6562abc049936ef657fa8a7895467b3470e26028'
    assert sha(C/'association/access-profile.json')==protocol['access_profile_sha256']
    assert sha(C/'ris-head.pt')==protocol['access_profile']['checkpoint_sha256']
    assert sha(TRACE)==read(D/'build.json')['traced']['sha256']
    extra=['--associationSlotUs=0'] if phase in ('standard','check-standard') else [protocol['access_profile']['cli']]
    os.environ['HOSPITAL_NS3_EXTRA_ARGS']=' '.join(extra)""")
text=text.replace('from common import *',"""from common import *
D=D/'association'
TRACE=D/'tracing/hospital-join-observe'""")
text=text.replace("        assert seed in DEV\n        assert phase=='dev' and seconds==60 or phase.startswith('check') and seconds<=60", """        assert seconds==60
        if phase in ('standard','spaced'):
            assert seed in protocol['development']['extra_seeds'] and arm=='ris-head'
        else:
            assert seed in DEV and phase in ('dev','check-standard')
    assert arm in ('ris-head','heuristic','geo-balanced','geo-stable','geo-sinr')""")
text=text.replace("observer_sha256=sha(TRACE),checkpoint_sha256=before,", """observer_sha256=sha(TRACE),checkpoint_sha256=before,extra_args=extra,
        profile_sha256=protocol['access_profile_sha256'] if extra[0].endswith('4000') else None,""")
dest=D/'code/join_scenario.py'
assert not dest.exists()
dest.write_text(text)
(B/'audit/runner-changes.patch').write_text(''.join(difflib.unified_diff(base.splitlines(True),text.splitlines(True),str(src),str(dest))))
print(sha(src),src);print(sha(dest),dest)
