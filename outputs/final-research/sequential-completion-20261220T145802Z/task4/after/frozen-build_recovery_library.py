#!/usr/bin/env python3
"""Build a private corrected ns-3.44 Wi-Fi library without touching vendor objects/libs.

Reuses this laptop's retained CMake objects and exact flags. Saves source patches,
commands and hashes. An existing output directory is never overwritten.
"""
from pathlib import Path
import argparse,shlex,subprocess,json,hashlib,difflib
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'vendor/ns-3.44-src'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True);a=ap.parse_args()
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=False);(out/'lib').mkdir();(out/'objects').mkdir();(out/'source').mkdir()
    flagsfile=SRC/'cmake-cache/src/wifi/CMakeFiles/wifi.dir/flags.make';linkfile=flagsfile.with_name('link.txt')
    flags={line.split(' = ',1)[0]:line.split(' = ',1)[1] for line in flagsfile.read_text().splitlines() if ' = ' in line}
    compile_flags=sum((shlex.split(flags[k]) for k in ['CXX_DEFINES','CXX_INCLUDES','CXX_FLAGS']),[])
    commands=[];originals={};objects={}
    for rel in ['model/block-ack-manager.cc','model/ht/ht-frame-exchange-manager.cc']:
        source=SRC/'src/wifi'/rel;before=source.read_text();s=before;originals[str(source)]=sha(source)
        if rel.endswith('/block-ack-manager.cc'):
            s=s.replace('namespace ns3\n{','namespace ns3\n{\nstatic uint64_t hospitalPendingUnblocks=0, hospitalOrphanedReleases=0;\nextern "C" uint64_t hospital_orphaned_mpdu_release_count() {return hospitalOrphanedReleases;}\nextern "C" uint64_t hospital_pending_ba_unblock_count() {return hospitalPendingUnblocks;}\n',1)
            old="""        m_originatorAgreements.erase(it);
    }
}

void
BlockAckManager::UpdateOriginatorAgreement"""
            new="""        const bool pending = it->second.first.IsPending();
        // Retiring the agreement must not orphan queued MPDUs in-flight.
        // Their acknowledgments can no longer be matched through this agreement.
        for (auto& mpdu : it->second.second) {
            if (!mpdu->IsQueued()) continue;
            if (mpdu->IsInFlight()) ++hospitalOrphanedReleases;
            for (const auto link : mpdu->GetInFlightLinkIds()) mpdu->ResetInFlight(link);
            mpdu->GetHeader().SetRetry();
        }
        m_originatorAgreements.erase(it);
        // Teardown may race with ADDBA setup. Release its queue block even
        // though no response timeout can find the erased agreement afterwards.
        if (!gcrGroupAddr.has_value() && !m_unblockPackets.IsNull()) {
            m_unblockPackets(recipient, tid);
            if (pending) ++hospitalPendingUnblocks;
        }
    }
}

void
BlockAckManager::UpdateOriginatorAgreement"""
            assert s.count(old)==1;s=s.replace(old,new)
        else:
            s=s.replace('namespace ns3\n{','namespace ns3\n{\nstatic uint64_t hospitalMissingBaResponses=0;\nextern "C" uint64_t hospital_missing_ba_delba_count() {return hospitalMissingBaResponses;}\n',1)
            old='                NS_LOG_DEBUG("There\'s not a valid agreement for this BlockAckReq");\n                return;'
            new='                NS_LOG_DEBUG("There\'s not a valid agreement for this BlockAckReq");\n                // A single-TID unicast peer needs DELBA recovery, not an\n                // unanswered BAR loop. Queue through normal MAC access/retry.\n                if (!blockAckReq.IsGcr()) {\n                    auto queue = m_mac->GetQosTxop(tid)->GetWifiMacQueue();\n                    const WifiContainerQueueId id(WIFI_MGT_QUEUE, WIFI_UNICAST, sender, std::nullopt);\n                    Ptr<WifiMpdu> queued;\n                    bool alreadyQueued = false;\n                    while ((queued = queue->PeekByQueueId(id, queued))) {\n                        if (!queued->GetHeader().IsAction()) continue;\n                        auto packet = queued->GetPacket()->Copy();\n                        WifiActionHeader action;\n                        packet->RemoveHeader(action);\n                        if (action.GetCategory() != WifiActionHeader::BLOCK_ACK ||\n                            action.GetAction().blockAck != WifiActionHeader::BLOCK_ACK_DELBA) continue;\n                        MgtDelBaHeader delba;\n                        packet->PeekHeader(delba);\n                        if (!delba.IsByOriginator() && delba.GetTid()==tid) {alreadyQueued=true;break;}\n                    }\n                    if (!alreadyQueued) {\n                        SendDelbaFrame(sender, tid, false, std::nullopt);\n                        ++hospitalMissingBaResponses;\n                    }\n                }\n                return;'
            assert s.count(old)==1;s=s.replace(old,new)
        staged=out/'source'/source.name;staged.write_text(s)
        (out/(source.name+'.patch')).write_text(''.join(difflib.unified_diff(before.splitlines(True),s.splitlines(True),fromfile=str(source),tofile=str(staged))))
        obj=out/'objects'/(source.name+'.o');objects[rel+'.o']=obj
        cmd=['/usr/bin/c++',*compile_flags,'-I'+str(source.parent),'-c',str(staged),'-o',str(obj)];commands.append(cmd)
        with (out/(source.name+'.build.log')).open('x') as log:subprocess.run(cmd,check=True,stdout=log,stderr=subprocess.STDOUT)
    cmd=shlex.split(linkfile.read_text());cmd[cmd.index('-o')+1]=str(out/'lib/libns3.44-wifi-optimized.so')
    for i,arg in enumerate(cmd):
        for rel,obj in objects.items():
            if arg=='CMakeFiles/wifi.dir/'+rel:cmd[i]=str(obj)
    commands.append(cmd)
    with (out/'link.log').open('x') as log:subprocess.run(cmd,cwd=SRC/'cmake-cache/src/wifi',check=True,stdout=log,stderr=subprocess.STDOUT)
    assert all(sha(Path(p))==h for p,h in originals.items())
    (out/'commands.json').write_text(json.dumps(commands,indent=2));(out/'source-hashes.json').write_text(json.dumps(originals,indent=2))
    (out/'manifest.json').write_text(json.dumps({str(p.relative_to(out)):sha(p) for p in out.rglob('*') if p.is_file()},indent=2))
    print(out/'lib')
if __name__=='__main__':main()
