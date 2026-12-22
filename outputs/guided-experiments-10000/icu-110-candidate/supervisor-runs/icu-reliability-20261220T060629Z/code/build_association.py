"""Build opt-in station passive scan spacing without touching the shared driver.
The production version has no extra trace collection. A second build adds the same timing
change to the previously validated observer, plus timestamped management transmissions.
"""
from common import *
import difflib,shlex,subprocess
check_inputs()
B=D/'association';BA=C/'association';N=Path('NS-3 Simulation')
assert sha(B/'protocol.json')=='cf0dac462d7a814cf787f53e6562abc049936ef657fa8a7895467b3470e26028'
def modify(x,instrumented):
    def append(marker,addition):
        nonlocal x
        assert x.count(marker)==1,marker
        x=x.replace(marker,marker+addition)
    append('#include <csignal>','\n#include <numeric>')
    append('double peakAge{0.};',r'''
    bool restoreScanDwell{false};
    Time baseScanDwell{Seconds(0)};''')
    append('++stream->assocEvents;',r'''
    if (stream->restoreScanDwell)
    {
        // A later loss or voluntary roam follows standard station timing.
        stream->staMac->SetAttribute("WaitBeaconTimeout", TimeValue(stream->baseScanDwell));
        stream->restoreScanDwell = false;
    }''')
    append('uint32_t seed = 1, bytes = 128, testDropFirst = 0;',r'''
    uint32_t associationSlotUs = 0;''')
    append('cli.AddValue("seed", "ns-3 seed", seed);',r'''
    cli.AddValue("associationSlotUs", "Initial passive scan spacing in us (0=legacy, 4000=staggered)", associationSlotUs);''')
    append('stream.staMac = staMac;',r'''
            // Commissioning rule, independent of workload and patient priority.
            // Only offset the end of the initial passive scan. Do not gate traffic,
            // move the traffic epoch, bypass L2, change AP choices or reduce retries.
            if (associationSlotUs)
            {
                if (associationSlotUs != 4000 || !staMac || std::gcd(17U, stations) != 1)
                {
                    std::cerr << "Unsupported initial scan spacing or station count\n";
                    return 13;
                }
                TimeValue dwell;
                staMac->GetAttribute("WaitBeaconTimeout", dwell);
                stream.baseScanDwell = dwell.Get();
                stream.restoreScanDwell = true;
                const auto rank = (17U * id + 7U) % stations;
                const auto delay = MicroSeconds(static_cast<uint64_t>(rank) * associationSlotUs);
                staMac->SetAttribute("WaitBeaconTimeout", TimeValue(dwell.Get() + delay));
            }''')
    if instrumented:
        append('const auto& header = psdu->GetHeader(i);',r'''
            if (header.IsAssocReq())
                Observe(stream, header.IsRetry() ? "assoc_retry_tx" : "assoc_tx",
                        -1, -1, "", -1, header.GetSequenceNumber());''')
    return x
def compile_case(old_path,folder,name,traced):
    dest=folder/(name+'.cc')
    before=old_path.read_text();after=modify(before,traced)
    assert not dest.exists()
    dest.write_text(after)
    (folder/(name+'.patch')).write_text(''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),str(old_path),str(dest))))
    script=(N/'scripts/build_ns3.sh').read_text()
    recipe=script[script.index('"$CXX" -std='):script.index('echo "Built')]
    recipe=recipe.replace('"$CXX"','g++').replace('$NS_BUILD',str((N/'vendor/ns-3.44-src/build').resolve()))
    recipe=recipe.replace('$ROOT/src/cpp/hospital-ns3.cc',str(dest)).replace('$ROOT/build/hospital-ns3',str(folder/name))
    cmd=shlex.split(recipe.replace('\\\n',' '))
    print(shlex.join(cmd),flush=True)
    subprocess.run(cmd,check=True)
    rec=dict(path=str(folder/name),sha256=sha(folder/name),source=str(dest),source_sha256=sha(dest),base=str(old_path),
        base_sha256=sha(old_path),patch_sha256=sha(folder/(name+'.patch')),recipe_sha256=sha(N/'scripts/build_ns3.sh'),cmd=cmd)
    print(rec['path'],rec['sha256'],flush=True)
    return rec
observer=compile_case(D/'tracing/hospital-observe.cc',B/'tracing','hospital-join-observe',True)
plain=compile_case(N/'src/cpp/hospital-ns3.cc',BA,'hospital-join',False)
save(B/'build.json',dict(traced=observer,production=plain,registration_sha256=sha(B/'protocol.json')))
