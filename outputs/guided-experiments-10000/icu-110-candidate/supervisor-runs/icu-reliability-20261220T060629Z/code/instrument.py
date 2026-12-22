"""Generate a trace-only build from the project's ns-3.44 driver and linker recipe.
Never change the historical source, build directory, libraries, simulator events or RNG.
"""
import difflib,hashlib,sys,subprocess,shlex
from pathlib import Path
n=Path('NS-3 Simulation')
d=Path(__file__).resolve().parents[1].relative_to(Path.cwd())
build=d/'tracing';build.mkdir(exist_ok=True)
src=n/'src/cpp/hospital-ns3.cc'
old=src.read_text()
x=old
def insert(start,extra,after=True):
    global x
    assert x.count(start)==1,start
    x=x.replace(start,start+extra if after else extra+start)
insert('#include "ns3/wifi-default-assoc-manager.h"', '\n#include "ns3/llc-snap-header.h"\n#include <filesystem>')
insert('double AlignAdaptiveSampleTime(',r'''
// Observer only. Each channel process owns a different CSV. Timestamp all callbacks in ns.
std::ofstream audit;
void Observe(const Stream* stream, const char* event, int64_t seq=-1, int64_t gen=-1,
             const std::string& detail="", int reason=-1, int wifiSeq=-1)
{
    if(!audit.is_open()) return;
    audit << Simulator::Now().GetNanoSeconds() << ',' << stream->ward << ',' << stream->station << ','
          << event << ',' << seq << ',' << gen << ',' << std::setprecision(12) << stream->txPowerDbm
          << ',' << stream->hasAssociation << ',' << stream->associatedBssid << ',' << detail
          << ',' << reason << ',' << wifiSeq << '\n';
}
void ObserveDropped(Stream* stream, WifiMacDropReason reason, Ptr<const WifiMpdu> mpdu)
{
    if(!audit.is_open() || !mpdu) return;
    auto& hdr=mpdu->GetHeader();
    int64_t seq=-1,gen=-1;
    std::string kind=hdr.GetTypeString();
    // Parse an unaggregated hospital uplink only. Never infer a sequence from callback timing.
    if(hdr.IsData() && (!hdr.IsQosData() || !hdr.IsQosAmsdu()) && mpdu->GetPacket()->GetSize()>=48)
    {
        auto p=mpdu->GetPacket()->Copy();
        LlcSnapHeader llc; Ipv4Header ip; UdpHeader udp; SeqTsHeader stamp;
        if(p->RemoveHeader(llc) && llc.GetType()==0x0800 && p->RemoveHeader(ip) &&
           ip.GetProtocol()==17 && p->GetSize()>=20 && p->RemoveHeader(udp) &&
           udp.GetDestinationPort()==9000 && p->RemoveHeader(stamp))
        {
            seq=stamp.GetSeq(); gen=stamp.GetTs().GetNanoSeconds(); kind="UDP";
        }
    }
    Observe(stream,"drop",seq,gen,kind,static_cast<int>(reason),hdr.GetSequenceNumber());
}

''',False)
insert('++stream->macFinalFailed;', ' Observe(stream,"final");')
insert('stream->hasAssociation=true; stream->everAssociated=true;', ' Observe(stream,"assoc");')
insert('stream->hasAssociation=false;', ' Observe(stream,"deassoc");')
insert('++stream->disassociationFramesAcked;', ' Observe(stream,"disassoc_ack");')
insert('stream->applicationPending.front();','\n    Observe(stream,"app_retry",pending.sequence,Seconds(pending.generation).GetNanoSeconds());')
insert('if(applied) control->appliedRisCodes[ward]=code;',r'''
    if(applied && audit.is_open())
        audit << Simulator::Now().GetNanoSeconds() << ',' << ward << ",-1,ris,-1,-1,,,," << code << ",-1,-1\n";''')
insert('eventFile.open(eventPath);',r'''
        if(auto path=std::getenv("HOSPITAL_TRACE_DIR"))
        {
            auto target=std::filesystem::path(path)/std::filesystem::path(eventPath).filename();
            if(std::filesystem::exists(target)) { std::cerr<<"Trace path exists\n"; return 11; }
            audit.open(target);
            if(!audit.is_open()) {std::cerr<<"Unable to open trace path\n"; return 11;}
            audit << "ns,ward,station,event,sequence,generation_ns,tx_dbm,associated,bssid,detail,reason,wifi_sequence\n";
        }''')
insert('staMac->TraceConnectWithoutContext("Assoc", MakeBoundCallback(&SensorAssoc, bound));',r'''
                if(!staMac->TraceConnectWithoutContext("DroppedMpdu", MakeBoundCallback(&ObserveDropped, bound)))
                {std::cerr<<"Missing DroppedMpdu trace\n"; return 12;}''')
insert('if (reschedule) ScheduleNextSend(control,stream);',r'''
        if(audit.is_open() && now<=4.)
        {
            std::ostringstream details;
            details << stream->packetCap << '|' << stream->interval << '|' << stream->adaptiveThreshold
                    << '|' << stream->adaptiveCooldown << '|' << int(stream->priorityTid) << '|' << stream->enabled;
            Observe(stream,"applied",-1,-1,details.str());
        }''')
source=build/'hospital-observe.cc'
source.write_text(x)
(build/'observe.patch').write_text(''.join(difflib.unified_diff(old.splitlines(True),x.splitlines(True),str(src),str(source))))
script=(n/'scripts/build_ns3.sh').read_text()
s=script[script.index('"$CXX" -std='):script.index('echo "Built')]
s=s.replace('"$CXX"','g++').replace('$NS_BUILD',str((n/'vendor/ns-3.44-src/build').resolve())).replace('$ROOT/src/cpp/hospital-ns3.cc',str(source)).replace('$ROOT/build/hospital-ns3',str(build/'hospital-observe'))
cmd=shlex.split(s.replace('\\\n',' '))
print(shlex.join(cmd),flush=True)
subprocess.run(cmd,check=True)
for p in (src,source,build/'hospital-observe'):
    print(hashlib.sha256(p.read_bytes()).hexdigest(),p)
