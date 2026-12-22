// Selected-scenario packet validation for ns-3.44.
#include "ns3/applications-module.h"
#include "ns3/bridge-module.h"
#include "ns3/core-module.h"
#include "ns3/csma-module.h"
#include "ns3/internet-module.h"
#include "ns3/mobility-module.h"
#include "ns3/propagation-module.h"
#include "ns3/wifi-module.h"
#include "ns3/wifi-default-assoc-manager.h"

#include <fstream>
#include <algorithm>
#include <iomanip>
#include <cmath>
#include <iostream>
#include <fstream>
#include <map>
#include <deque>
#include <sstream>
#include <limits>
#include <set>
#include <regex>
#include <cstdlib>
#include <sys/socket.h>
#include <unistd.h>
#include <cerrno>
#include <csignal>

extern "C" uint64_t hospital_missing_ba_delba_count();
extern "C" uint64_t hospital_pending_ba_unblock_count();
extern "C" uint64_t hospital_orphaned_mpdu_release_count();
using namespace ns3;

// Explicit target-AP policy for a single-SSID extended service set. The STA
// still executes the standard scan/association exchange; this manager only
// constrains which advertised candidate may be returned to StaWifiMac.
class TargetApAssocManager : public WifiDefaultAssocManager
{
  public:
    static TypeId GetTypeId()
    {
        static TypeId tid = TypeId("ns3::TargetApAssocManager")
            .SetParent<WifiDefaultAssocManager>()
            .AddConstructor<TargetApAssocManager>();
        return tid;
    }
    void SetTargetBssid(Mac48Address target) { m_target = target; }
    bool Compare(const StaWifiMac::ApInfo& lhs, const StaWifiMac::ApInfo& rhs) const override
    {
        if (lhs.m_bssid == m_target && rhs.m_bssid != m_target) return true;
        if (rhs.m_bssid == m_target && lhs.m_bssid != m_target) return false;
        return WifiDefaultAssocManager::Compare(lhs, rhs);
    }
  protected:
    bool CanBeReturned(const StaWifiMac::ApInfo& ap) const override
    {
        return (m_target == Mac48Address::GetBroadcast() || ap.m_bssid == m_target) &&
               WifiDefaultAssocManager::CanBeReturned(ap);
    }
  private:
    Mac48Address m_target{Mac48Address::GetBroadcast()};
};
NS_OBJECT_ENSURE_REGISTERED(TargetApAssocManager);

// Expose the standard management-frame TXOP selection to the simulator adapter
// without changing StaWifiMac association or queue behavior.
class HospitalStaWifiMac : public StaWifiMac
{
  public:
    static TypeId GetTypeId()
    {
        static TypeId tid = TypeId("ns3::HospitalStaWifiMac")
            .SetParent<StaWifiMac>()
            .AddConstructor<HospitalStaWifiMac>()
            // Task 9 (opt-in): make-before-break roaming. Default false keeps the
            // acknowledged over-the-air Disassociation (break-before-make) path.
            .AddAttribute("MakeBeforeBreak", "Verify the target from recent beacons, roam without "
                          "waiting for an over-the-air Disassociation ACK, and release the old AP over "
                          "the wired distribution system after the target confirms association",
                          BooleanValue(false), MakeBooleanAccessor(&HospitalStaWifiMac::m_mbb),
                          MakeBooleanChecker())
            .AddAttribute("MbbVerifyAge", "Maximum age (s) of the last target beacon",
                          DoubleValue(1.0), MakeDoubleAccessor(&HospitalStaWifiMac::m_mbbVerifyAge),
                          MakeDoubleChecker<double>(0.))
            .AddAttribute("MbbMinSnrDb", "Minimum SNR (dB) of the last target beacon",
                          DoubleValue(10.), MakeDoubleAccessor(&HospitalStaWifiMac::m_mbbMinSnrDb),
                          MakeDoubleChecker<double>())
            .AddAttribute("MbbReleaseTimeout", "Release the old AP via the DS if the target has not "
                          "confirmed within this time (s)",
                          DoubleValue(1.0), MakeDoubleAccessor(&HospitalStaWifiMac::m_mbbReleaseTimeout),
                          MakeDoubleChecker<double>(0.))
            .AddAttribute("DsReleaseLatency", "Wired distribution-system release latency (s)",
                          DoubleValue(0.002), MakeDoubleAccessor(&HospitalStaWifiMac::m_dsLatency),
                          MakeDoubleChecker<double>(0.))
            .AddAttribute("MbbMinPredictedRxDbm", "Also accept a target whose ns-3 path budget for the "
                          "RIS code of this same action predicts at least this level (dBm); -inf "
                          "(default) keeps beacon-only verification",
                          DoubleValue(-std::numeric_limits<double>::infinity()),
                          MakeDoubleAccessor(&HospitalStaWifiMac::m_mbbMinPredictedRxDbm),
                          MakeDoubleChecker<double>());
        return tid;
    }
    bool m_mbb{false};
    double m_mbbVerifyAge{1.0}, m_mbbMinSnrDb{10.}, m_mbbReleaseTimeout{1.0}, m_dsLatency{0.002};
    double m_mbbMinPredictedRxDbm{-std::numeric_limits<double>::infinity()};
    void QueueDisassociationFrame(Mac48Address bssid, Ptr<Packet> packet)
    {
        WifiMacHeader header;
        header.SetType(WIFI_MAC_MGT_DISASSOCIATION);
        header.SetAddr1(bssid);
        header.SetAddr2(GetAddress());
        header.SetAddr3(bssid);
        header.SetDsNotFrom();
        header.SetDsNotTo();
        Ptr<WifiMpdu> mpdu = Create<WifiMpdu>(packet, header);
        if (!GetQosSupported())
            GetTxop()->Queue(mpdu);
        else if (!GetWifiRemoteStationManager()->GetQosSupported(bssid))
            GetBEQueue()->Queue(mpdu);
        else
            GetVOQueue()->Queue(mpdu);
    }
};
NS_OBJECT_ENSURE_REGISTERED(HospitalStaWifiMac);


struct Receiver;
struct ControlTick;
struct PendingSample { uint32_t sequence; double generation; Ptr<Packet> packet; bool submitted{false}; };
struct Stream
{
    uint32_t sent{0}, received{0};
    uint32_t station{0};
    double lastGeneration{1.}, lastEvent{1.}, integral{0.}, delaySum{0.};
    // Duplicate suppression is deliberately bounded. A sliding recent window
    // is sufficient for UDP reorder protection and avoids O(run length) state.
    std::set<uint32_t> sequences;
    std::ofstream* eventFile{nullptr};
    Ptr<Socket> sender;
    double interval{0.25};
    // Optional per-sensor event-triggered sampling. Threshold is measured from
    // the latest server-delivered generation timestamp; cooldown is measured
    // from the latest local sample. Zero threshold preserves periodic mode.
    double adaptiveThreshold{0.}, adaptiveCooldown{0.05};
    // Python's lightweight simulator advances decisions on a fixed interval.
    // In adaptive parity mode, round sample events up to that grid. A zero
    // quantum preserves the historical continuous-time event scheduler.
    double samplingQuantum{0.};
    // Per-sensor offset of that 50 ms decision grid (the sensor's own start phase
    // modulo the quantum). Without it every adaptive sample in the hospital fell on
    // the same instants, synchronising mutually hidden sensors into collisions.
    // Zero stagger (parity tests) gives offset 0 and the original common grid.
    double gridOffset{0.};
    double lastSampleTime{0.}, nextSampleTime{0.};
    // Adaptive mode only: Python's per-patient sampling timer (Patient.next_sample_s).
    // Periodic sample -> now+interval, adaptive sample -> now+cooldown, backpressure
    // retry -> now+min(cooldown, quantum). Negative = not yet initialised.
    double timerDue{-1.};
    // The application-level queue mirrors Python's pending patient packets.
    // ns-3 MAC queue occupancy alone is not equivalent: after final MAC failure
    // the MPDU disappears while the Python packet remains pending for retry.
    std::deque<PendingSample> applicationPending;
    bool serviceEnabled{false};
    double serviceBps{0.}, serviceCreditBits{0.};
    uint32_t serviceQueueLimit{8}, serviceQueueDropped{0}, serviceSuperseded{0};
    bool adaptiveBackpressure{false};
    uint32_t testDropRemaining{0};
    double lastApplicationSend{-std::numeric_limits<double>::infinity()};
    double txPowerDbm{17.};
    // Nonzero caps limit newly admitted application packets per controller
    // interval. Samples remain offered load and excess samples are explicit
    // cap drops. Wi-Fi MAC retransmissions for admitted frames are unaffected.
    uint32_t packetCap{0}; // 0 means uncapped
    uint32_t packetCapSent{0};
    uint32_t packetCapDropped{0};
    uint64_t applicationSubmitted{0};
    int64_t packetCapEpoch{-1};
    double packetCapPeriod{1.};
    uint8_t priorityTid{0};
    double generationStop{std::numeric_limits<double>::infinity()};
    uint32_t ward{0};
    EventId nextSend;
    Receiver* owner{nullptr};
    // Per-sensor radio accounting (Claude final smoke test). Counted from ns-3
    // traces of this sensor's own PHY/MAC, so energy and retries need no
    // proportional allocation. txPowerRatioSum sums P_tx / P_nominal per data MPDU.
    bool enabled{true};
    uint64_t dataMpduTx{0}, dataMpduRetries{0}, otherFramesTx{0};
    double txPowerRatioSum{0.}, nominalPowerW{0.05};
    uint64_t macFailed{0}, macFinalFailed{0}, queueExpired{0}, queueDropped{0};
    uint64_t assocEvents{0}, deassocEvents{0}, incompleteBaTeardowns{0};
    uint64_t handoverRequests{0}, handoverConfirmations{0};
    uint64_t handoverRejections{0};
    uint64_t disassociationFramesAcked{0}, oldApAssociationReleases{0};
    bool disassociationPending{false};
    bool disassociationAcked{false};
    double lastDisassociationSend{-std::numeric_limits<double>::infinity()};
    uint32_t pendingRoamWard{0};
    ControlTick* control{nullptr};
    Ptr<TargetApAssocManager> pendingAssociationManager;
    Ptr<ApWifiMac> pendingOldAp;
    Mac48Address pendingOldBssid;
    uint32_t requestedAp{std::numeric_limits<uint32_t>::max()};
    bool everAssociated{false};
    double handoverRequestTime{0.}, lastAssociationTime{0.}, lastDeassociationTime{0.}, lastHandoverTime{0.};
    double requestedApPredictedRxDbm{-std::numeric_limits<double>::infinity()};
    uint64_t beaconInfoFrames{0}, requestedApBeaconFrames{0};
    Mac48Address requestedBssid;
    std::map<std::string,uint64_t> beaconBssids;
    // Task 9 make-before-break state (unused unless MakeBeforeBreak=true).
    std::map<Mac48Address,std::pair<double,double>> beaconLastSeen; // BSSID -> (time s, SNR dB)
    bool mbbDeferred{false}, dsReleasePending{false};
    Ptr<ApWifiMac> dsReleaseAp; Mac48Address dsReleaseBssid; double dsReleaseSince{0.};
    uint64_t mbbHandovers{0}, mbbUnverifiedFallbacks{0}, dsReleases{0}, dsReleaseTimeouts{0},
             dsReleaseOnRetarget{0}, mbbModelVerified{0};
    double peakAge{0.};
    uint64_t arpDropped{0}, ipDropped{0}, forcedReassociations{0};
    // --server-arp-prefill: this sensor's ARP cache and how often the provisioned
    // server entry had to be restored after ns-3 cleared it (link/association events).
    Ptr<ArpCache> arpCache;
    uint64_t arpReprovisions{0};
    Ptr<HospitalStaWifiMac> staMac;
    Ptr<TargetApAssocManager> associationManager;
    Ptr<Ipv4L3Protocol> ipv4;
    Ptr<WifiMacQueue> queue;
    Ptr<WifiPhy> phy;
    Mac48Address associatedBssid;
    bool hasAssociation{false};
};

double AlignAdaptiveSampleTime(const Stream* stream, double due)
{
    if (!stream || stream->adaptiveThreshold <= 0. || stream->samplingQuantum <= 0.)
        return due;
    const double epoch = 1.0 + stream->gridOffset; // packet-time origin + sensor phase
    const double ticks = std::ceil((due - epoch - 1e-10) / stream->samplingQuantum);
    return std::max(due, epoch + std::max(0.0, ticks) * stream->samplingQuantum);
}

struct Receiver
{
    std::map<uint32_t, Stream> streams;
    std::map<Mac48Address, uint32_t> stationByMac;
    std::vector<uint32_t> associatedAp;
    std::vector<double> stationSinrSum;
    std::vector<uint64_t> stationSinrSamples;
    std::vector<std::map<uint8_t,uint64_t>> stationTidCounts;
    uint64_t testInjectedDrops{0};
    std::vector<double> stationSignalDbmSum, stationSignalDbmMin;
    uint64_t failedAttempts{0}, finalFailures{0};
    double sinrLinearSum{0.}; uint64_t sinrSamples{0};
    std::vector<std::string> tickEvents;
    uint64_t tickEventsDropped{0};
    std::vector<Stream*> byStation;
    void DataFailed(Mac48Address) { ++failedAttempts; }
    void FinalFailure(Mac48Address) { ++finalFailures; }
    void Receive(Ptr<Socket> socket)
    {
        Address from;
        while (auto packet = socket->RecvFrom(from))
        {
            const auto source = InetSocketAddress::ConvertFrom(from).GetIpv4().Get();
            auto& stream = streams.at(source);
            SeqTsHeader header;
            packet->RemoveHeader(header);
            if (stream.testDropRemaining > 0)
            {
                // Deterministic server-side loss injection used only by parity
                // regression tests; it is excluded from scientific measurements.
                --stream.testDropRemaining;
                ++testInjectedDrops;
                if (stream.owner && stream.owner->tickEvents.size() < 10000)
                {
                    std::ostringstream event; event << std::setprecision(12)
                        << "{\"event\":\"test_injected_drop\",\"station\":" << stream.station
                        << ",\"sequence\":" << header.GetSeq() << ",\"generation_s\":"
                        << header.GetTs().GetSeconds() << "}";
                    stream.owner->tickEvents.push_back(event.str());
                }
                continue;
            }
            if (!stream.sequences.insert(header.GetSeq()).second)
            {
                continue;
            }
            if (stream.sequences.size() > 2048) stream.sequences.erase(stream.sequences.begin());
            const double now = Simulator::Now().GetSeconds();
            const double elapsed = now - stream.lastEvent;
            const double generation = header.GetTs().GetSeconds();
            const auto delivered = header.GetSeq();
            const auto before = stream.applicationPending.size();
            stream.applicationPending.erase(
                std::remove_if(stream.applicationPending.begin(), stream.applicationPending.end(),
                    [&](const PendingSample& pending) {
                        // Queued service mirrors wardrl.hospital.sim: a successful
                        // newest-first attempt discards every older queued sample.
                        return pending.sequence == delivered ||
                               (stream.serviceEnabled && pending.sequence < delivered); }),
                stream.applicationPending.end());
            if (stream.serviceEnabled && before > stream.applicationPending.size() + 1)
                stream.serviceSuperseded += before - stream.applicationPending.size() - 1;
            if (stream.eventFile)
            {
                *stream.eventFile << "received," << stream.station << ',' << header.GetSeq() << ','
                                  << std::setprecision(12) << generation << ',' << now << ','
                                  << (now - generation) << ',' << stream.txPowerDbm << '\n';
            }
            if (stream.owner && stream.owner->tickEvents.size()<10000)
            {
                std::ostringstream event; event<<std::setprecision(12)
                    <<"{\"event\":\"received\",\"station\":"<<stream.station
                    <<",\"sequence\":"<<header.GetSeq()<<",\"generation_s\":"<<generation
                    <<",\"server_receive_s\":"<<now<<",\"delivered\":true}";
                stream.owner->tickEvents.push_back(event.str());
            }
            else if (stream.owner) ++stream.owner->tickEventsDropped;
            stream.peakAge = std::max(stream.peakAge, now - stream.lastGeneration);
            stream.integral += elapsed * (stream.lastEvent - stream.lastGeneration + elapsed / 2);
            stream.lastEvent = now;
            stream.lastGeneration = std::max(stream.lastGeneration, generation);
            stream.delaySum += now - generation;
            ++stream.received;
        }
    }
};

void MonitorRxForAp(Receiver* receiver, uint32_t ap, Ptr<const Packet> packet, uint16_t,
                    WifiTxVector, MpduInfo, SignalNoiseDbm signalNoise, uint16_t)
{
    // MonitorSnifferRx observes overheard management/control frames too.
    // Count only decodable sensor uplink data frames at their associated AP.
    WifiMacHeader header;
    if (!packet->PeekHeader(header) || !header.IsData()) return;
    auto source = receiver->stationByMac.find(header.GetAddr2());
    if (source == receiver->stationByMac.end() || source->second >= receiver->associatedAp.size()
        || receiver->associatedAp[source->second] != ap) return;
    const uint8_t tid = header.IsQosData() ? header.GetQosTid() : 0;
    if (source->second < receiver->stationTidCounts.size())
        ++receiver->stationTidCounts[source->second][tid];
    const double ratio = std::pow(10., (signalNoise.signal - signalNoise.noise) / 10.);
    if (std::isfinite(ratio) && ratio >= 0.)
    {
        receiver->sinrLinearSum += ratio; ++receiver->sinrSamples;
        receiver->stationSinrSum[source->second] += ratio;
        ++receiver->stationSinrSamples[source->second];
        receiver->stationSignalDbmSum[source->second] += signalNoise.signal;
        receiver->stationSignalDbmMin[source->second] = std::min(receiver->stationSignalDbmMin[source->second], signalNoise.signal);
    }
}

// ---- DIAGNOSTIC LIFECYCLE TRACE (observation only, HOSPITAL_LIFECYCLE_TRACE=<dir>) ----
static std::string g_lifeTag;  // basename of this process's packet-event CSV
static std::ofstream* LifeFile()
{
    static std::ofstream* file = [] () -> std::ofstream* {
        const char* dir = std::getenv("HOSPITAL_LIFECYCLE_TRACE");
        if (!dir || !*dir) return nullptr;
        auto* f = new std::ofstream(std::string(dir) + "/lifecycle-" + (g_lifeTag.empty() ? std::to_string(::getpid()) : g_lifeTag));
        *f << std::unitbuf;  // every record reaches disk even though the process exits without closing
        *f << "time_s,station,event,detail\n";
        return f;
    }();
    return file;
}
static void Life(const Stream* stream, const std::string& event, const std::string& detail = "")
{
    auto* f = LifeFile();
    if (!f || !stream) return;
    *f << std::setprecision(12) << Simulator::Now().GetSeconds() << ',' << stream->station << ','
       << event << ",\"" << detail << "\"\n";
}
template <class T> static std::string Str(const T& v) { std::ostringstream o; o << v; return o.str(); }
// Per-sensor trace sinks. Bound to the Stream of the sensor that owns the device.
void SensorPsduTx(Stream* stream, WifiConstPsduMap psduMap, WifiTxVector, double txPowerW)
{
    for (const auto& [staId, psdu] : psduMap)
    {
        for (std::size_t i = 0; i < psdu->GetNMpdus(); ++i)
        {
            const auto& header = psdu->GetHeader(i);
            Life(stream, header.IsData() ? "tx_data" : "tx_mgmt_ctrl",
                 std::string(header.GetTypeString()) + " to=" + Str(header.GetAddr1()) + " seq=" +
                 std::to_string(header.GetSequenceNumber()) + " retry=" + std::to_string(header.IsRetry()) +
                 " app_pending=" + std::to_string(stream->applicationPending.size()) +
                 " assoc=" + std::to_string(stream->staMac && stream->staMac->IsAssociated()));
            if (header.IsData())
            {
                ++stream->dataMpduTx;
                if (header.IsRetry()) ++stream->dataMpduRetries;
                stream->txPowerRatioSum += txPowerW / std::max(stream->nominalPowerW, 1e-30);
            }
            else ++stream->otherFramesTx;
        }
    }
}
void SensorMacFailed(Stream* stream, Mac48Address a) { Life(stream, "mac_data_failed", Str(a)); ++stream->macFailed; }
void SensorMacFinalFailed(Stream* stream, Mac48Address a)
{
    Life(stream, "mac_final_failed", Str(a));
    ++stream->macFinalFailed;
    if (stream->serviceEnabled)
        for (auto& pending : stream->applicationPending) pending.submitted = false;
}
// A recipient may have installed its reorder buffer before its ADDBA response
// was lost. If the originator abandons setup, retire the peer agreement using
// a real acknowledged DELBA rather than leaving it to wait for 64 MPDUs.
void RetireIncompleteBa(Stream* stream, Mac48Address recipient, uint8_t tid)
{
    if (!stream || !stream->enabled || !stream->staMac || !stream->staMac->IsAssociated() ||
        stream->staMac->GetBssid(0) != recipient) return;
    auto edca = stream->staMac->GetQosTxop(tid);
    if (!edca) return;
    auto agreement = edca->GetBaManager()->GetAgreementAsOriginator(recipient, tid);
    if (!agreement || !agreement->get().IsNoReply()) return;
    auto ht = DynamicCast<HtFrameExchangeManager>(stream->staMac->GetFrameExchangeManager(0));
    if (!ht) return;
    ht->SendDelbaFrame(recipient, tid, true, std::nullopt);
    ++stream->incompleteBaTeardowns;
}
void SensorBaAgreementState(Stream* stream, Time, Mac48Address recipient,
                            uint8_t tid, OriginatorBlockAckAgreement::State state)
{
    // The trace fires before SetState; defer until the transition is complete.
    if (state == OriginatorBlockAckAgreement::NO_REPLY)
        Simulator::ScheduleNow(&RetireIncompleteBa, stream, recipient, tid);
}

// Managed-network option: the central server's neighbour entry is administratively
// provisioned. ns-3 clears ARP cache entries on link events after start-up, so the
// entry is restored whenever it is missing or no longer resolved, instead of only
// once before the simulation starts (where it had no effect).
bool g_prefillServerArp=false; Ipv4Address g_serverIp; Address g_serverMac;
void ProvisionServerArp(Stream* stream)
{
    if (!g_prefillServerArp || !stream || !stream->arpCache) return;
    auto entry=stream->arpCache->Lookup(g_serverIp);
    if (entry && (entry->IsPermanent() || entry->IsAlive() || entry->IsWaitReply())) return;
    if (!entry) entry=stream->arpCache->Add(g_serverIp);
    entry->SetMacAddress(g_serverMac);
    entry->MarkPermanent();
    ++stream->arpReprovisions;
}

void DsRelease(Stream* stream);
void SensorAssoc(Stream* stream, Mac48Address bssid)
{
    Life(stream, "assoc", Str(bssid));
    ProvisionServerArp(stream);
    ++stream->assocEvents;
    if (stream->everAssociated && stream->associatedBssid != bssid)
    { ++stream->handoverConfirmations; stream->lastHandoverTime=Simulator::Now().GetSeconds(); }
    stream->lastAssociationTime=Simulator::Now().GetSeconds();
    stream->associatedBssid=bssid; stream->hasAssociation=true; stream->everAssociated=true;
    if (stream->dsReleasePending && stream->staMac)
        Simulator::Schedule(Seconds(stream->staMac->m_dsLatency), &DsRelease, stream);
    // Association confirmation ends the pending request. Keeping the old target
    // latched after a later disassociation prevented the controller from
    // retrying that target or selecting a new reachable AP.
    stream->requestedAp=std::numeric_limits<uint32_t>::max();
}
void CompleteWardRoams(ControlTick* control, uint32_t ward);
void SensorDeAssoc(Stream* stream, Mac48Address)
{ Life(stream, "deassoc", std::string("disassociation_pending=") + std::to_string(stream->disassociationPending) + " pending_target_mgr=" + std::to_string(bool(stream->pendingAssociationManager))); ++stream->deassocEvents; stream->lastDeassociationTime=Simulator::Now().GetSeconds(); stream->hasAssociation=false;
    if (stream->disassociationPending && stream->control)
        Simulator::Schedule(NanoSeconds(1), &CompleteWardRoams, stream->control, stream->pendingRoamWard);
}
void SensorBeaconInfo(Stream* stream, StaWifiMac::ApInfo info)
{
    if ((stream->hasAssociation && info.m_bssid == stream->associatedBssid) ||
        info.m_bssid == stream->requestedBssid || info.m_bssid == stream->pendingOldBssid)
        Life(stream, "beacon", Str(info.m_bssid) + " snr_db=" + Str(10*std::log10(std::max(info.m_snr,1e-30))));
    ++stream->beaconInfoFrames;
    std::ostringstream address; address << info.m_bssid;
    ++stream->beaconBssids[address.str()];
    stream->beaconLastSeen[info.m_bssid] = {Simulator::Now().GetSeconds(), 10. * std::log10(std::max(info.m_snr, 1e-30))};
    if (stream->requestedAp != std::numeric_limits<uint32_t>::max() &&
        info.m_bssid == stream->requestedBssid)
        ++stream->requestedApBeaconFrames;
}
void SensorQueueExpired(Stream* stream, Ptr<const WifiMpdu>) { ++stream->queueExpired; }
void SensorQueueDropped(Stream* stream, Ptr<const WifiMpdu>) { ++stream->queueDropped; }

// ns-3's public STA NotifyChannelSwitching() changes only local STA state. It
// does not transmit a Disassociation management frame, so the old AP retains
// the station in its AID table. Repeated roaming then consumes a new AID on
// every return until the IEEE 802.11 AID space (1..2007) is exhausted. Queue a
// standards-shaped Disassociation MPDU on the associated STA's management
// access category and begin scanning only after that exact MPDU is ACKed.
void BeginTargetScan(Stream* stream);
void CompleteWardRoams(ControlTick* control, uint32_t ward);
void SensorManagementMpduAcked(Stream* stream, Ptr<const WifiMpdu> mpdu);
bool QueueDisassociation(Stream* stream, Ptr<ApWifiMac> oldAp);
void SensorArpDropped(Stream* stream, Ptr<const Packet>) { ++stream->arpDropped; }
void SensorIpDropped(Stream* stream, const Ipv4Header&, Ptr<const Packet>, Ipv4L3Protocol::DropReason, Ptr<Ipv4>, uint32_t) { ++stream->ipDropped; }

// Server-side AoI integral of one stream up to `now` (latest valid generation).
double AoiIntegralTo(const Stream* stream, double now)
{
    const double elapsed = std::max(0., now - stream->lastEvent);
    return stream->integral + elapsed * (stream->lastEvent - stream->lastGeneration + elapsed / 2);
}

using LinkKey = std::pair<uint32_t,uint32_t>;
struct ControlTick
{
    Receiver* receiver{};
    std::vector<Stream*> streams;
    std::vector<Ptr<WifiPhy>> phys;
    std::vector<Ptr<Node>> nodes;
    std::vector<uint32_t> sensorWards;
    std::map<LinkKey,std::map<int,double>> linkLosses;
    std::map<LinkKey,uint32_t> linkWards;
    Ptr<MatrixPropagationLossModel> propagation;
    int fd{-1};
    double period{1.};
    double interval{0.25};
    double powerDbm{17.};
    double staggerFraction{0.9};
    uint32_t bytes{128};
    uint64_t priorSent{0}, priorReceived{0}, priorPacketCapDropped{0};
    std::map<uint32_t,double> wardIntervals;
    std::map<uint32_t,double> stationIntervals;
    std::map<uint32_t,double> stationSamplingThresholds;
    std::map<uint32_t,double> stationSamplingCooldowns;
    std::map<uint32_t,int> wardCodes;
    std::map<uint32_t,int> appliedRisCodes;
    std::map<uint32_t, std::vector<Stream*>> pendingWardRoams;
    std::map<uint32_t, int> pendingWardRisCodes;
    std::map<uint32_t, bool> pendingApEnabled;
    std::vector<Ssid> apSsids;
    std::vector<Mac48Address> apBssids;
    std::vector<Ptr<WifiPhy>> apPhys;
    std::vector<Ptr<ApWifiMac>> apMacs;
    std::vector<bool> apEnabled;
    // Dynamic large-scale shadowing gain (dB) per sensor->AP link, set by the
    // controller each tick from the shared Python scenario; 0 dB when absent.
    std::map<LinkKey,double> linkShadowDb;
};

void SetSchedulingTid(Stream* stream, uint8_t tid)
{
    if (tid != 0 && tid != 4 && tid != 6)
    {
        std::cerr << "Unsupported scheduling TID; expected BE=0, VI=4, VO=6\n";
        std::exit(10);
    }
    stream->priorityTid = tid;
    // The IP ToS is mapped by ns-3 to SocketPriorityTag, which WifiMac uses to
    // select the corresponding EDCA access category on actual sensor MPDUs.
    const uint8_t tos = tid == 6 ? 0x10 : (tid == 4 ? 0x18 : 0x00);
    if (stream->sender) stream->sender->SetIpTos(tos);
    if (stream->staMac) stream->queue = stream->staMac->GetTxopQueue(QosUtilsMapTidToAc(tid));
}

bool AdmitNewApplicationPacket(Stream* stream, double now)
{
    if (stream->packetCap == 0) return true;
    const auto epoch = static_cast<int64_t>(std::floor(
        std::max(0., now - 1.) / std::max(stream->packetCapPeriod, 1e-6)));
    if (epoch != stream->packetCapEpoch)
    {
        stream->packetCapEpoch = epoch;
        stream->packetCapSent = 0;
    }
    if (stream->packetCapSent >= stream->packetCap)
    {
        ++stream->packetCapDropped;
        if (stream->eventFile)
            *stream->eventFile << "cap_dropped," << stream->station << ',' << (stream->sent-1)
                               << ',' << std::setprecision(12) << now << ",,,"
                               << stream->txPowerDbm << '\n';
        if (stream->owner && stream->owner->tickEvents.size() < 10000)
        {
            std::ostringstream event; event << std::setprecision(12)
                << "{\"event\":\"cap_dropped\",\"station\":" << stream->station
                << ",\"sequence\":" << (stream->sent-1) << ",\"generation_s\":"
                << now << ",\"cap_per_interval\":" << stream->packetCap << "}";
            stream->owner->tickEvents.push_back(event.str());
        }
        return false;
    }
    ++stream->packetCapSent;
    return true;
}

// Optional application service model. Unlike admission caps, fractional credit
// is carried between 50 ms service decisions and an unserved sample stays queued.
// Wi-Fi contention, retransmissions and delivery feedback remain ns-3 events.
void ServicePending(Stream* stream)
{
    const double now = Simulator::Now().GetSeconds();
    const double quantum = stream->samplingQuantum > 0. ? stream->samplingQuantum : .05;
    const double bits = stream->control->bytes * 8.;
    stream->serviceCreditBits = std::min(bits - 1., stream->serviceCreditBits)
                               + stream->serviceBps * quantum;
    if (stream->enabled && stream->serviceBps > 0. && stream->serviceCreditBits >= bits &&
        !stream->applicationPending.empty() && (!stream->queue || stream->queue->GetNPackets() == 0))
    {
        // Python attempts queue[-1]: the newest queued sample, not the oldest.
        auto& newest = stream->applicationPending.back();
        ProvisionServerArp(stream);
        if (stream->sender->Send(newest.packet->Copy()) >= 0)
        {
            newest.submitted = true;
            stream->serviceCreditBits -= bits;
            ++stream->applicationSubmitted;
            stream->lastApplicationSend = now;
        }
    }
    if (now + quantum < stream->generationStop)
        Simulator::Schedule(Seconds(quantum), &ServicePending, stream);
}

void QueueServiceSample(Stream* stream, const SeqTsHeader& header, Ptr<Packet> packet, double now)
{
    // Evict oldest waiting data, not the sample currently at the MAC. Otherwise
    // a same-time sampling event counts that in-flight sample as dropped even
    // though its already submitted frame subsequently reaches the server.
    if (stream->applicationPending.size() >= stream->serviceQueueLimit)
    {
        auto waiting = std::find_if(stream->applicationPending.begin(), stream->applicationPending.end(),
                                   [](const PendingSample& pending) { return !pending.submitted; });
        if (waiting != stream->applicationPending.end()) stream->applicationPending.erase(waiting);
        else { ++stream->serviceQueueDropped; return; }
        ++stream->serviceQueueDropped;
    }
    stream->applicationPending.push_back({header.GetSeq(), now, packet->Copy()});
}

double ShadowDb(const ControlTick* control, const LinkKey& key)
{
    const auto found=control->linkShadowDb.find(key);
    return found==control->linkShadowDb.end() ? 0. : found->second;
}

void ApplyLink(ControlTick* control, const LinkKey& key)
{
    const auto paths=control->linkLosses.find(key);
    if (paths==control->linkLosses.end()) return;
    int code=-1;
    if (const auto ward=control->linkWards.find(key); ward!=control->linkWards.end())
        if (const auto selected=control->wardCodes.find(ward->second);
            selected!=control->wardCodes.end() && paths->second.contains(selected->second))
            code=selected->second;
    const auto base=paths->second.find(code);
    if (base==paths->second.end()) return;
    control->propagation->SetLoss(
        control->nodes.at(key.first)->GetObject<MobilityModel>(),
        control->nodes.at(key.second)->GetObject<MobilityModel>(),base->second-ShadowDb(control,key));
}

uint32_t ActiveApIndex(const ControlTick* control, const Stream* stream)
{
    if (!stream || !stream->hasAssociation)
        return std::numeric_limits<uint32_t>::max();
    const auto bssid = stream->associatedBssid;
    const auto found = std::find(control->apBssids.begin(), control->apBssids.end(), bssid);
    return found == control->apBssids.end()
        ? std::numeric_limits<uint32_t>::max()
        : static_cast<uint32_t>(std::distance(control->apBssids.begin(), found));
}

void ApplyRis(ControlTick* control, uint32_t ward, int code)
{
    bool applied=false;
    for (const auto& [key, alternatives]:control->linkLosses)
    {
        const auto edgeWard=control->linkWards.find(key);
        if (edgeWard==control->linkWards.end() || edgeWard->second!=ward) continue;
        auto selected=alternatives.find(code);
        if (selected==alternatives.end()) continue;
        control->propagation->SetLoss(
            control->nodes.at(key.first)->GetObject<MobilityModel>(),
            control->nodes.at(key.second)->GetObject<MobilityModel>(),selected->second-ShadowDb(control,key));
        applied=true;
    }
    if(applied) control->appliedRisCodes[ward]=code;
}

bool QueueDisassociation(Stream* stream, Ptr<ApWifiMac> oldAp)
{
    if (!stream || !stream->staMac || !stream->staMac->IsAssociated()) return false;
    const auto bssid = stream->staMac->GetBssid(0);
    if (bssid == Mac48Address::GetBroadcast() || bssid.IsGroup()) return false;
    // IEEE 802.11 reason code 3: the station is leaving the BSS.
    const uint8_t reason[2] = {3, 0};
    stream->staMac->QueueDisassociationFrame(bssid, Create<Packet>(reason, sizeof(reason)));
    stream->pendingOldAp = oldAp;
    stream->pendingOldBssid = bssid;
    stream->disassociationPending = true;
    stream->disassociationAcked = false;
    stream->lastDisassociationSend = Simulator::Now().GetSeconds();
    Life(stream, "queue_disassociation", Str(bssid));
    return true;
}

// The old AP's Disassociation handler is private in ns-3.44. Model the
// distribution-system (wired backbone) release notification, as in an
// IAPP/802.11r over-the-DS transition, by delivering the same Disassociation
// MPDU to that handler instead of over the failing air link.
using ApReceiveFn = void (ApWifiMac::*)(Ptr<const WifiMpdu>, uint8_t);
ApReceiveFn ApReceiveAccess();
template <ApReceiveFn F> struct ApReceiveTap { friend ApReceiveFn ApReceiveAccess() { return F; } };
template struct ApReceiveTap<&ApWifiMac::Receive>;

void DsRelease(Stream* stream)
{
    if (!stream || !stream->dsReleasePending || !stream->dsReleaseAp || !stream->staMac) return;
    WifiMacHeader header;
    header.SetType(WIFI_MAC_MGT_DISASSOCIATION);
    header.SetAddr1(stream->dsReleaseAp->GetAddress());
    header.SetAddr2(stream->staMac->GetAddress());
    header.SetAddr3(stream->dsReleaseBssid);
    header.SetDsNotFrom();
    header.SetDsNotTo();
    const uint8_t reason[2] = {3, 0};
    auto mpdu = Create<WifiMpdu>(Create<Packet>(reason, sizeof(reason)), header);
    (PeekPointer(stream->dsReleaseAp)->*ApReceiveAccess())(mpdu, 0);
    const auto& stations = stream->dsReleaseAp->GetStaList(0);
    const auto address = stream->staMac->GetAddress();
    if (std::none_of(stations.begin(), stations.end(), [&](const auto& e) { return e.second == address; }))
        ++stream->oldApAssociationReleases;
    ++stream->dsReleases;
    stream->dsReleasePending = false;
    stream->dsReleaseAp = nullptr;
}

void BeginTargetScan(Stream* stream)
{
    if (!stream || !stream->disassociationPending || !stream->staMac ||
        !stream->pendingAssociationManager)
        return;
    Life(stream, "begin_target_scan", std::string("sta_associated=") + std::to_string(stream->staMac->IsAssociated()) +
         " disassoc_acked=" + std::to_string(stream->disassociationAcked));
    if (stream->pendingOldAp)
    {
        const auto& stations = stream->pendingOldAp->GetStaList(0);
        const auto address = stream->staMac->GetAddress();
        const bool remains = std::any_of(stations.begin(), stations.end(),
            [&](const auto& entry) { return entry.second == address; });
        if (!remains) ++stream->oldApAssociationReleases;
        if (stream->mbbDeferred && remains)
        {
            stream->dsReleasePending = true;
            stream->dsReleaseAp = stream->pendingOldAp;
            stream->dsReleaseBssid = stream->pendingOldBssid;
            stream->dsReleaseSince = Simulator::Now().GetSeconds();
        }
    }
    stream->mbbDeferred = false;
    if (stream->associationManager &&
        stream->associationManager != stream->pendingAssociationManager)
        stream->associationManager->Dispose();
    stream->associationManager = stream->pendingAssociationManager;
    stream->staMac->SetAssocManager(stream->associationManager);
    stream->pendingAssociationManager = nullptr;
    stream->pendingOldAp = nullptr;
    stream->disassociationPending = false;
    stream->disassociationAcked = false;
    stream->staMac->SetAttribute("ActiveProbing", BooleanValue(true));
    stream->staMac->NotifyChannelSwitching(0);
}

void CompleteWardRoams(ControlTick* control, uint32_t ward)
{
    auto it = control->pendingWardRoams.find(ward);
    if (it == control->pendingWardRoams.end()) return;
    auto& roams = it->second;
    // The finite MAC retry train can also end before the AP receives the
    // management frame. Keep retrying that same requested handover at controller
    // ticks; do not depend on new application samples or replace the manager.
    for (auto* stream : roams)
    {
        if (stream->disassociationAcked || !stream->pendingOldAp || !stream->staMac ||
            Simulator::Now().GetSeconds() - stream->lastDisassociationSend < control->period)
            continue;
        const auto& stations = stream->pendingOldAp->GetStaList(0);
        const auto address = stream->staMac->GetAddress();
        if (std::any_of(stations.begin(), stations.end(),
                        [&](const auto& entry) { return entry.second == address; }))
            QueueDisassociation(stream, stream->pendingOldAp);
    }
    const auto stillReleasing = [](const Stream* stream) {
            if (stream->disassociationAcked) return false;
            // Without a local association the STA cannot transmit (another)
            // Disassociation, so AP-side release proof can never come from it.
            // Holding it only keeps it unassociated outside its target scan.
            if (stream->staMac && !stream->staMac->IsAssociated()) return false;
            // The AP can release its AID after receiving Disassociation even
            // when the return ACK is lost. Waiting forever for that ACK strands
            // every station in this ward's shared-phase handover barrier.
            if (!stream->pendingOldAp || !stream->staMac) return true;
            const auto& stations = stream->pendingOldAp->GetStaList(0);
            const auto address = stream->staMac->GetAddress();
            return std::any_of(stations.begin(), stations.end(),
                               [&](const auto& entry) { return entry.second == address; });
        };
    for (auto* stream : roams)
        Life(stream, "roam_poll", std::string("still_releasing=") + std::to_string(stillReleasing(stream)) +
             " sta_associated=" + std::to_string(stream->staMac && stream->staMac->IsAssociated()) +
             " acked=" + std::to_string(stream->disassociationAcked) + " members=" + std::to_string(roams.size()));
    if (std::any_of(roams.begin(), roams.end(), stillReleasing))
    {
        // Releasing the STA's old local association does not retune the shared
        // RIS. Once its own AP released it, let that STA scan while other peers
        // finish; retaining a local association to a released AP only drops data.
        std::vector<Stream*> ready;
        for (auto* stream : roams) if (!stillReleasing(stream)) ready.push_back(stream);
        roams.erase(std::remove_if(roams.begin(), roams.end(),
                    [&](Stream* stream) { return !stillReleasing(stream); }), roams.end());
        for (auto* stream : ready) BeginTargetScan(stream);
        return;
    }
    if (const auto code = control->pendingWardRisCodes.find(ward);
        code != control->pendingWardRisCodes.end())
    {
        ApplyRis(control, ward, code->second);
        control->pendingWardRisCodes.erase(code);
    }
    // If an AP is being failed in the same action, keep it powered until every
    // station represented in its AP-side table has completed the acknowledged
    // disassociation. This makes failover loss explicit without leaking AIDs.
    for (auto apIt = control->pendingApEnabled.begin(); apIt != control->pendingApEnabled.end(); )
    {
        const uint32_t ap = apIt->first;
        bool allReleased = ap < control->apMacs.size() && control->apMacs[ap];
        if (allReleased)
        {
            const auto& stations = control->apMacs[ap]->GetStaList(0);
            for (const auto& [aid, address] : stations)
            {
                const auto candidate = std::find_if(control->streams.begin(), control->streams.end(),
                    [&](const Stream* stream) {
                        return stream->staMac && stream->staMac->GetAddress() == address;
                    });
                if (candidate == control->streams.end() || !(*candidate)->disassociationPending ||
                    !(*candidate)->disassociationAcked)
                { allReleased = false; break; }
            }
        }
        if (allReleased)
        {
            control->apEnabled[ap] = apIt->second;
            if (apIt->second) control->apPhys[ap]->ResumeFromSleep();
            else control->apPhys[ap]->SetSleepMode();
            apIt = control->pendingApEnabled.erase(apIt);
        }
        else ++apIt;
    }
    const auto ready = roams;
    control->pendingWardRoams.erase(it);
    for (auto* stream : ready) BeginTargetScan(stream);
}

void SensorManagementMpduAcked(Stream* stream, Ptr<const WifiMpdu> mpdu)
{
    if (!stream || !mpdu || !stream->disassociationPending) return;
    const auto& header = mpdu->GetHeader();
    if (!header.IsDisassociation() || header.GetAddr1() != stream->pendingOldBssid) return;
    ++stream->disassociationFramesAcked;
    stream->disassociationAcked = true;
    Life(stream, "disassociation_acked", Str(header.GetAddr1()));
    if (stream->control)
        Simulator::Schedule(NanoSeconds(1), &CompleteWardRoams, stream->control,
                            stream->pendingRoamWard);
}

void ParseWardMap(const std::string& json, const std::string& field,
                  std::map<uint32_t,double>& output)
{
    const auto start=json.find("\""+field+"\""); if(start==std::string::npos)return;
    const auto open=json.find('{',start), close=json.find('}',open); if(open==std::string::npos||close==std::string::npos)return;
    const std::string object=json.substr(open,close-open+1);
    const std::regex pair("\"([0-9]+)\"\\s*:\\s*([-+]?[0-9]+(?:\\.[0-9]+)?)");
    for(std::sregex_iterator i(object.begin(),object.end(),pair),end;i!=end;++i)
        output[static_cast<uint32_t>(std::stoul((*i)[1]))]=std::stod((*i)[2]);
}

void ParseWardCodes(const std::string& json, const std::string& field,
                    std::map<uint32_t,int>& output)
{
    const auto start=json.find("\""+field+"\""); if(start==std::string::npos)return;
    const auto open=json.find('{',start), close=json.find('}',open); if(open==std::string::npos||close==std::string::npos)return;
    const std::string object=json.substr(open,close-open+1);
    const std::regex pair("\"([0-9]+)\"\\s*:\\s*([0-9]+)");
    for(std::sregex_iterator i(object.begin(),object.end(),pair),end;i!=end;++i)
        output[static_cast<uint32_t>(std::stoul((*i)[1]))]=std::stoi((*i)[2]);
}

double AdaptiveWake(const Stream* stream, double now)
{
    // Earliest time the Python rule could generate: the timer, or the AoI trigger
    // measured from the *current* latest delivered generation (re-evaluated on wake).
    const double quantum=stream->samplingQuantum>0. ? stream->samplingQuantum : .05;
    const double trigger=std::max(stream->lastGeneration+stream->adaptiveThreshold,
                                  stream->lastSampleTime+stream->adaptiveCooldown);
    double wake=std::min(stream->timerDue, trigger);
    if (wake<=now+1e-9) wake=now+quantum;  // trigger armed but blocked (queue): poll next step
    return AlignAdaptiveSampleTime(stream,wake);
}

void SendAdaptive(Ptr<Socket> socket, Stream* stream, uint32_t bytes);

void Send(Ptr<Socket> socket, Stream* stream, uint32_t bytes)
{
    const double now=Simulator::Now().GetSeconds();
    if (now >= stream->generationStop) return;
    if (stream->adaptiveThreshold>0. && stream->samplingQuantum>0.) { SendAdaptive(socket,stream,bytes); return; }
    const double periodicDue=stream->lastSampleTime+stream->interval;
    const double adaptiveDue=stream->adaptiveThreshold>0.
        ? std::max(stream->lastGeneration+stream->adaptiveThreshold,
                   stream->lastSampleTime+stream->adaptiveCooldown)
        : std::numeric_limits<double>::infinity();
    const bool adaptiveTrigger=adaptiveDue+1e-9<periodicDue && adaptiveDue<=now+1e-9;
    // Match the configured backpressure rule: do not create a newer sample
    // while an earlier MAC frame is still queued. Retry at the smaller of the
    // cooldown and 50 ms controller quantum; no packet is silently discarded.
    if (stream->adaptiveThreshold>0. && stream->queue && stream->queue->GetNPackets()>0)
    {
        stream->nextSampleTime=AlignAdaptiveSampleTime(stream,
            now+std::min(stream->adaptiveCooldown,stream->samplingQuantum>0.
                ? stream->samplingQuantum : .05));
        stream->nextSend=Simulator::Schedule(Seconds(std::max(1e-6,stream->nextSampleTime-now)),
                                             &Send,socket,stream,bytes);
        return;
    }
    SeqTsHeader header;
    header.SetSeq(stream->sent++);
    if (stream->eventFile)
    {
        const double now = Simulator::Now().GetSeconds();
        *stream->eventFile << "generated," << stream->station << ',' << header.GetSeq() << ','
                           << std::setprecision(12) << now << ",,," << stream->txPowerDbm << '\n';
    }
    if (stream->owner && stream->owner->tickEvents.size()<10000)
    {
        std::ostringstream event; event<<std::setprecision(12)
            <<"{\"event\":\"generated\",\"station\":"<<stream->station
            <<",\"sequence\":"<<(stream->sent-1)<<",\"generation_s\":"
            <<Simulator::Now().GetSeconds()<<",\"tx_power_dbm\":"<<stream->txPowerDbm<<"}";
        stream->owner->tickEvents.push_back(event.str());
    }
    // A cap drop is still an offered packet: its sequence and generation time
    // have already been recorded above. It is rejected before the socket/MAC,
    // so admitted packets retain the unmodified Wi-Fi retry behavior.
    if (!AdmitNewApplicationPacket(stream, now))
    {
        stream->lastSampleTime=now;
        const double nextPeriod=now+(adaptiveTrigger?stream->adaptiveCooldown:stream->interval);
        const double nextAdaptive=stream->adaptiveThreshold>0.
            ? std::max(stream->lastGeneration+stream->adaptiveThreshold,
                       now+stream->adaptiveCooldown)
            : std::numeric_limits<double>::infinity();
        stream->nextSampleTime=AlignAdaptiveSampleTime(stream,std::min(nextPeriod,nextAdaptive));
        stream->nextSend=Simulator::Schedule(Seconds(std::max(1e-6,stream->nextSampleTime-now)),
                                             &Send,socket,stream,bytes);
        return;
    }
    auto packet = Create<Packet>(bytes);
    packet->AddHeader(header);
    ProvisionServerArp(stream);  // ns-3 clears ARP entries at link-up; restore before sending
    if (stream->serviceEnabled) QueueServiceSample(stream, header, packet, now);
    else if (socket->Send(packet) >= 0) ++stream->applicationSubmitted;
    stream->lastSampleTime=now;
    const double nextPeriod=now+(adaptiveTrigger?stream->adaptiveCooldown:stream->interval);
    const double nextAdaptive=stream->adaptiveThreshold>0.
        ? std::max(stream->lastGeneration+stream->adaptiveThreshold,
                   now+stream->adaptiveCooldown)
        : std::numeric_limits<double>::infinity();
    stream->nextSampleTime=AlignAdaptiveSampleTime(stream,std::min(nextPeriod,nextAdaptive));
    stream->nextSend=Simulator::Schedule(Seconds(std::max(1e-6,stream->nextSampleTime-now)),
                                         &Send,socket,stream,bytes);
}

void EmitSample(Ptr<Socket> socket, Stream* stream, uint32_t bytes, double now)
{
    SeqTsHeader header;
    header.SetSeq(stream->sent++);
    if (stream->eventFile)
        *stream->eventFile << "generated," << stream->station << ',' << header.GetSeq() << ','
                           << std::setprecision(12) << now << ",,," << stream->txPowerDbm << '\n';
    if (stream->owner && stream->owner->tickEvents.size()<10000)
    {
        std::ostringstream event; event<<std::setprecision(12)
            <<"{\"event\":\"generated\",\"station\":"<<stream->station
            <<",\"sequence\":"<<(stream->sent-1)<<",\"generation_s\":"
            <<now<<",\"tx_power_dbm\":"<<stream->txPowerDbm<<"}";
        stream->owner->tickEvents.push_back(event.str());
    }
    if (!AdmitNewApplicationPacket(stream, now))
    {
        stream->lastSampleTime=now;
        stream->lastApplicationSend=now;
        return;
    }
    ProvisionServerArp(stream);  // ns-3 clears ARP entries at link-up; restore before sending
    auto packet = Create<Packet>(bytes);
    packet->AddHeader(header);
    if (stream->serviceEnabled)
        QueueServiceSample(stream, header, packet, now);
    else if (stream->adaptiveThreshold > 0. && stream->samplingQuantum > 0.)
        stream->applicationPending.push_back({header.GetSeq(), now, packet->Copy()});
    if (!stream->serviceEnabled && socket->Send(packet) >= 0) ++stream->applicationSubmitted;
    stream->lastSampleTime=now;
    stream->lastApplicationSend=now;
}

void RetryOldestPending(Ptr<Socket> socket, Stream* stream, uint32_t bytes, double now)
{
    if (stream->applicationPending.empty()) return;
    const auto pending = stream->applicationPending.front();
    auto packet = pending.packet->Copy();
    ProvisionServerArp(stream);
    socket->Send(packet);
    Life(stream, "app_retry", "seq=" + std::to_string(pending.sequence));
    stream->lastApplicationSend=now;
    if (stream->eventFile)
        *stream->eventFile << "retry," << stream->station << ',' << pending.sequence << ','
                           << std::setprecision(12) << pending.generation << ",,,"
                           << stream->txPowerDbm << '\n';
}

void SendAdaptive(Ptr<Socket> socket, Stream* stream, uint32_t bytes)
{
    // Event-level mirror of wardrl.hospital.sim adaptive sampling (one decision per
    // wake, evaluated with current delivery and queue state):
    //   timer due:  queue non-empty -> backpressure retry; else periodic sample.
    //   otherwise:  sample iff queue empty, AoI(now) >= threshold and cooldown elapsed.
    // The previous scheduler fixed the AoI trigger time at the preceding send and was
    // never re-evaluated after a newer delivery, so it sampled at the cooldown rate.
    const double now=Simulator::Now().GetSeconds();
    if (stream->timerDue<0.) stream->timerDue=stream->nextSampleTime;
    const double quantum=stream->samplingQuantum;
    const bool applicationQueued=stream->adaptiveBackpressure && !stream->applicationPending.empty();
    const bool queued=applicationQueued || (stream->queue && stream->queue->GetNPackets()>0);
    // Match Python backpressure at the application packet level, not just the
    // transient 802.11 MAC queue. If the radio permanently drops an MPDU, the
    // packet remains pending and is retried with its original sequence and
    // generation timestamp. A later valid delivery clears the pending record.
    if (applicationQueued)
    {
        if ((!stream->queue || stream->queue->GetNPackets()==0) &&
            now-stream->lastApplicationSend+1e-9>=quantum && !stream->serviceEnabled)
            RetryOldestPending(socket,stream,bytes,now);
        // Retry polling is separate from Python's next_sample_s. Overwriting
        // the sample timer here would trigger a new sample immediately after
        // delivery and would turn every loss into a workload-rate change.
        stream->nextSampleTime=AlignAdaptiveSampleTime(stream,now+quantum);
        stream->nextSend=Simulator::Schedule(Seconds(std::max(1e-6,stream->nextSampleTime-now)),
                                             &Send,socket,stream,bytes);
        return;
    }
    bool sample=false;
    if (now+1e-9>=stream->timerDue)
    {
        if (queued) stream->timerDue=now+std::min(stream->adaptiveCooldown,quantum);
        else { sample=true; stream->timerDue=now+stream->interval; }
    }
    else if (!queued && now-stream->lastGeneration+1e-9>=stream->adaptiveThreshold
             && now+1e-9>=stream->lastSampleTime+stream->adaptiveCooldown)
    { sample=true; stream->timerDue=now+stream->adaptiveCooldown; }
    if (sample) EmitSample(socket,stream,bytes,now);
    stream->nextSampleTime=(stream->adaptiveBackpressure && !stream->applicationPending.empty())
        ? AlignAdaptiveSampleTime(stream,now+quantum) : AdaptiveWake(stream,now);
    stream->nextSend=Simulator::Schedule(Seconds(std::max(1e-6,stream->nextSampleTime-now)),
                                         &Send,socket,stream,bytes);
}

void ScheduleNextSend(ControlTick* control, Stream* stream)
{
    stream->nextSend.Cancel();
    if (!stream->enabled) return;
    const double now=Simulator::Now().GetSeconds();
    if (stream->adaptiveThreshold>0. && stream->samplingQuantum>0.)
    {
        // Thresholds arrive with the first controller tick; samples generated before
        // that went through the periodic path, so re-derive the timer if it is stale.
        if (stream->timerDue<0. || stream->timerDue<=stream->lastSampleTime+1e-9)
            stream->timerDue=std::max(now,stream->lastSampleTime+stream->interval);
        stream->nextSampleTime=std::max(now+1e-6,AdaptiveWake(stream,now-1e-6));
        stream->nextSend=Simulator::Schedule(Seconds(std::max(1e-6,stream->nextSampleTime-now)),
                                              &Send,stream->sender,stream,control->bytes);
        return;
    }
    const double periodic=std::max(now+1e-6,stream->lastSampleTime+stream->interval);
    const double adaptive=stream->adaptiveThreshold>0.
        ? std::max(stream->lastGeneration+stream->adaptiveThreshold,
                   stream->lastSampleTime+stream->adaptiveCooldown)
        : std::numeric_limits<double>::infinity();
    stream->nextSampleTime=AlignAdaptiveSampleTime(stream,std::min(periodic,adaptive));
    stream->nextSend=Simulator::Schedule(Seconds(std::max(1e-6,stream->nextSampleTime-now)),
                                          &Send,stream->sender,stream,control->bytes);
}

void SetSensorPower(Stream* stream, double dbm)
{
    stream->txPowerDbm=dbm;
    if (stream->phy)
    {
        stream->phy->SetAttribute("TxPowerStart",DoubleValue(dbm));
        stream->phy->SetAttribute("TxPowerEnd",DoubleValue(dbm));
    }
}

void ControllerTick(ControlTick* control)
{
    if (control->fd < 0) return;
    // Recheck AP-side release independently of the ACK callback. A lost ACK
    // must not make completion depend on generating another application sample.
    std::vector<uint32_t> pendingWards;
    for (const auto& [ward, streams] : control->pendingWardRoams) pendingWards.push_back(ward);
    for (const auto ward : pendingWards) CompleteWardRoams(control, ward);
    uint64_t sent=0, received=0, capDrops=0; double ageSum=0., peakAge=0.;
    const double now=Simulator::Now().GetSeconds();
    for (auto* stream: control->streams) ProvisionServerArp(stream);
    for (const auto* stream: control->streams)
    {
        if (stream->station < control->receiver->associatedAp.size())
            control->receiver->associatedAp[stream->station] = ActiveApIndex(control, stream);
        sent += stream->sent; received += stream->received; capDrops += stream->packetCapDropped;
        const double age=std::max(0.,now-stream->lastGeneration);
        ageSum+=age; peakAge=std::max(peakAge,age);
    }
    std::ostringstream state;
    state << std::setprecision(12) << "{\"time_s\":" << now
          << ",\"generated_delta\":" << sent-control->priorSent
          << ",\"received_delta\":" << received-control->priorReceived
          << ",\"generated_total\":" << sent << ",\"received_total\":" << received
          << ",\"pdr\":" << static_cast<double>(received)/std::max<uint64_t>(sent,1)
          << ",\"mean_age_s\":" << ageSum/std::max<size_t>(control->streams.size(),1)
          << ",\"maximum_age_s\":" << peakAge
          << ",\"mac_failed_data_attempts\":" << control->receiver->failedAttempts
          << ",\"mac_final_data_failures\":" << control->receiver->finalFailures
          << ",\"packet_cap_drops_total\":" << capDrops
          << ",\"packet_cap_drops_delta\":" << capDrops-control->priorPacketCapDropped
          << ",\"missing_ba_delba_responses\":" << hospital_missing_ba_delba_count()
          << ",\"orphaned_mpdu_releases\":" << hospital_orphaned_mpdu_release_count()
          << ",\"pending_ba_unblocks\":" << hospital_pending_ba_unblock_count()
          << ",\"test_injected_drops\":" << control->receiver->testInjectedDrops
          << ",\"applied_ris_codes\":{";
    bool firstRis=true;
    for(const auto& [ward,code]:control->appliedRisCodes)
    { if(!firstRis)state<<',';firstRis=false;state<<'\"'<<ward<<"\":"<<code; }
    state << "},\"events_dropped\":" << control->receiver->tickEventsDropped
          << ",\"mean_rx_sinr_linear\":"
          << (control->receiver->sinrSamples ? control->receiver->sinrLinearSum/control->receiver->sinrSamples : 0.)
          << ",\"ap_enabled\":[";
    for(size_t ap=0;ap<control->apEnabled.size();++ap)
    { if(ap)state<<',';state<<(control->apEnabled[ap]?1:0); }
    state << "],\"per_station\":[";
    for(size_t i=0;i<control->streams.size();++i)
    {
        const auto* stream=control->streams[i]; if(i)state<<',';
        state<<"{\"station\":"<<stream->station<<",\"ward\":"<<stream->ward
             <<",\"generated\":"<<stream->sent<<",\"received\":"<<stream->received
             <<",\"incomplete_ba_teardowns\":"<<stream->incompleteBaTeardowns
             <<",\"application_submitted\":"<<stream->applicationSubmitted
             <<",\"packet_cap_drops\":"<<stream->packetCapDropped
             <<",\"packet_cap\":"<<stream->packetCap
             <<",\"packet_cap_admitted_current_interval\":"<<stream->packetCapSent
             <<",\"age_s\":"<<std::max(0.,now-stream->lastGeneration)
             <<",\"aoi_integral_s2\":"<<AoiIntegralTo(stream,now)
             <<",\"peak_age_s\":"<<std::max(stream->peakAge,now-stream->lastGeneration)
             <<",\"delay_sum_s\":"<<stream->delaySum
             <<",\"ap_index\":";
        const auto actualAp = ActiveApIndex(control, stream);
        if (actualAp == std::numeric_limits<uint32_t>::max()) state << "null";
        else state << actualAp;
        // AP-side view of the same association: 1 if the AP MAC has this station in
        // its association table, 0 if the station believes it is associated but the AP
        // does not (lost association handshake), null when the station is unassociated.
        state << ",\"ap_has_station\":";
        if (actualAp == std::numeric_limits<uint32_t>::max() || actualAp >= control->apMacs.size()
            || !control->apMacs[actualAp] || !stream->staMac) state << "null";
        else state << (control->apMacs[actualAp]->IsAssociated(
            Mac48Address::ConvertFrom(stream->staMac->GetAddress())).has_value() ? 1 : 0);
        state
             <<",\"latest_generation_s\":"<<stream->lastGeneration
             <<",\"last_application_send_s\":"<<std::max(1.,stream->lastApplicationSend)
             <<",\"application_pending_packets\":"<<stream->applicationPending.size()
             <<",\"roam_pending\":"<<stream->disassociationPending
             <<",\"roam_ack\":"<<stream->disassociationAcked
             <<",\"roam_last_send_s\":"<<std::max(0.,stream->lastDisassociationSend)
             <<",\"roam_old_ap_holds\":"<<([&]() {
                if (!stream->pendingOldAp || !stream->staMac) return -1;
                const auto& stations=stream->pendingOldAp->GetStaList(0);
                const auto address=stream->staMac->GetAddress();
                return std::any_of(stations.begin(),stations.end(),[&](const auto& entry){return entry.second==address;}) ? 1 : 0;
             })()
             <<",\"ward_roam_members\":"<<([&]() {
                std::ostringstream ids;ids<<'[';bool first=true;
                const auto it=control->pendingWardRoams.find(stream->ward);
                if(it!=control->pendingWardRoams.end())for(const auto* peer:it->second){
                    if(!first)ids<<',';first=false;ids<<peer->station;}
                ids<<']';return ids.str();
             })()

             <<",\"service_bps\":"<<stream->serviceBps
             <<",\"service_credit_bits\":"<<stream->serviceCreditBits
             <<",\"service_queue_dropped\":"<<stream->serviceQueueDropped
             <<",\"service_superseded\":"<<stream->serviceSuperseded
             <<",\"interval_s\":"<<stream->interval
             <<",\"enabled\":"<<(stream->enabled?1:0)
             <<",\"tx_power_dbm\":"<<stream->txPowerDbm
             <<",\"data_mpdu_tx\":"<<stream->dataMpduTx
             <<",\"data_mpdu_retries\":"<<stream->dataMpduRetries
             <<",\"other_frames_tx\":"<<stream->otherFramesTx
             <<",\"tx_power_ratio_sum\":"<<stream->txPowerRatioSum
             <<",\"mac_failed\":"<<stream->macFailed
             <<",\"mac_final_failed\":"<<stream->macFinalFailed
             <<",\"queue_expired\":"<<stream->queueExpired
             <<",\"queue_dropped\":"<<stream->queueDropped
             <<",\"arp_dropped\":"<<stream->arpDropped<<",\"ip_dropped\":"<<stream->ipDropped
             <<",\"arp_reprovisions\":"<<stream->arpReprovisions
             <<",\"forced_reassociations\":"<<stream->forcedReassociations
             <<",\"assoc_events\":"<<stream->assocEvents
             <<",\"deassoc_events\":"<<stream->deassocEvents
             <<",\"handover_requests\":"<<stream->handoverRequests
             <<",\"handover_confirmations\":"<<stream->handoverConfirmations
             <<",\"handover_rejections\":"<<stream->handoverRejections
             <<(stream->staMac && stream->staMac->m_mbb ? ",\"mbb_handovers\":"+std::to_string(stream->mbbHandovers)
                +",\"mbb_unverified_fallbacks\":"+std::to_string(stream->mbbUnverifiedFallbacks)
                +",\"ds_releases\":"+std::to_string(stream->dsReleases)
                +",\"ds_release_timeouts\":"+std::to_string(stream->dsReleaseTimeouts)
                +",\"ds_release_on_retarget\":"+std::to_string(stream->dsReleaseOnRetarget)
                +",\"mbb_model_verified\":"+std::to_string(stream->mbbModelVerified)
                +",\"ds_release_pending\":"+std::to_string(int(stream->dsReleasePending)) : std::string())
             <<",\"disassociation_frames_acked\":"<<stream->disassociationFramesAcked
             <<",\"old_ap_association_releases\":"<<stream->oldApAssociationReleases
             <<",\"handover_request_time_s\":"<<stream->handoverRequestTime
             <<",\"requested_ap_predicted_rx_dbm\":";
        if(std::isfinite(stream->requestedApPredictedRxDbm)) state<<stream->requestedApPredictedRxDbm;
        else state<<"null";
        state
             <<",\"last_association_time_s\":"<<stream->lastAssociationTime
             <<",\"last_deassociation_time_s\":"<<stream->lastDeassociationTime
             <<",\"last_handover_time_s\":"<<stream->lastHandoverTime
             <<",\"beacon_info_frames\":"<<stream->beaconInfoFrames
             <<",\"requested_ap_beacon_frames\":"<<stream->requestedApBeaconFrames
             <<",\"seen_bssids\":{";
        bool firstBssid=true;
        for(const auto& [bssid,count]:stream->beaconBssids)
        { if(!firstBssid)state<<',';firstBssid=false;state<<'\"'<<bssid<<"\":"<<count; }
        state<<"},\"requested_bssid\":\""<<stream->requestedBssid<<"\""
             <<",\"requested_ap_index\":";
        if(stream->requestedAp==std::numeric_limits<uint32_t>::max()) state << "null";
        else state << stream->requestedAp;
        state
             <<",\"mac_queue_packets\":"<<(stream->queue?stream->queue->GetNPackets():0)
             <<",\"sinr_samples\":"<<control->receiver->stationSinrSamples[stream->station]
             <<",\"sinr_sum_linear\":"<<control->receiver->stationSinrSum[stream->station]
             <<",\"rx_signal_dbm_sum\":"<<control->receiver->stationSignalDbmSum[stream->station]
             <<",\"sinr_mean_linear\":";
        const auto count=control->receiver->stationSinrSamples[stream->station];
        state<<(count?control->receiver->stationSinrSum[stream->station]/count:0.)<<'}';
    }
    state<<"],\"events\":[";
    for(size_t i=0;i<control->receiver->tickEvents.size();++i)
    { if(i)state<<','; state<<control->receiver->tickEvents[i]; }
    state<<"]}\n";
    control->receiver->tickEvents.clear();
    control->receiver->tickEventsDropped=0;
    const auto text=state.str();
    size_t sentBytes=0;
    while(sentBytes<text.size())
    {
        // write()/read() rather than send()/recv(): identical on a connected stream
        // socket, and permitted by seccomp sandboxes that filter socket syscalls
        // (the Codex workspace sandbox returned EPERM for send/recv). SIGPIPE is
        // ignored when a controller fd is used, which replaces MSG_NOSIGNAL.
        const auto n=::write(control->fd,text.data()+sentBytes,text.size()-sentBytes);
        if(n<0&&errno==EINTR)continue;
        if(n<=0){std::cerr<<"Controller connection lost; stopping\n";std::exit(4);}
        sentBytes+=static_cast<size_t>(n);
    }
    control->priorSent=sent; control->priorReceived=received; control->priorPacketCapDropped=capDrops;
    std::string line; char buffer[4096];
    // Read one newline-terminated action. Actions longer than 1 MiB are rejected
    // loudly instead of being truncated (the previous 4 KiB cap cut silently).
    while (line.empty() || line.back()!='\n')
    {
        const auto n=::read(control->fd,buffer,sizeof(buffer));
        if (n<0 && errno==EINTR) continue;
        // A persistent run is meaningless without its controller: stop instead of
        // simulating on uncontrolled (the process used to outlive a killed controller).
        if (n<=0) { std::cerr<<"Controller connection lost; stopping\n"; std::exit(4); }
        line.append(buffer,static_cast<size_t>(n));
        if (line.size()>(1u<<20)) { std::cerr<<"Controller action exceeds 1 MiB\n"; std::exit(3); }
    }
    line.pop_back();
    std::smatch match;
    if (std::regex_search(line,match,std::regex("\\\"interval_s\\\"\\s*:\\s*([0-9]+(?:\\.[0-9]+)?)")))
        control->interval=std::clamp(std::stod(match[1]),0.05,2.0);
    bool globalPower=false;
    if (std::regex_search(line,match,std::regex("\\\"tx_power_dbm\\\"\\s*:\\s*([-+]?[0-9]+(?:\\.[0-9]+)?)")))
    { control->powerDbm=std::clamp(std::stod(match[1]),0.0,20.0); globalPower=true; }
    ParseWardMap(line,"sampling_intervals_s",control->wardIntervals);
    ParseWardMap(line,"station_sampling_intervals_s",control->stationIntervals);
    ParseWardMap(line,"station_sampling_thresholds_s",control->stationSamplingThresholds);
    ParseWardMap(line,"station_sampling_cooldowns_s",control->stationSamplingCooldowns);
    std::map<uint32_t,double> stationPacketCaps;
    ParseWardMap(line,"station_packet_caps",stationPacketCaps);
    std::map<uint32_t,double> stationServiceBps, stationServiceQueueLimits;
    ParseWardMap(line,"station_service_bps",stationServiceBps);
    ParseWardMap(line,"station_service_queue_limits",stationServiceQueueLimits);
    std::map<uint32_t,double> stationPriorityTids;
    ParseWardMap(line,"station_priority_tids",stationPriorityTids);
    ParseWardCodes(line,"ris_codes",control->wardCodes);
    std::map<uint32_t,double> stationAp;
    ParseWardMap(line,"station_ap_association",stationAp);
    std::map<uint32_t,double> stationReassociate;
    ParseWardMap(line,"station_reassociate",stationReassociate);
    std::set<uint32_t> wardsChangingAssociation;
    for (const auto& [station, targetValue] : stationAp)
    {
        if (station >= control->receiver->byStation.size()) continue;
        auto* stream = control->receiver->byStation[station];
        const auto target = static_cast<uint32_t>(std::llround(targetValue));
        if (stream && target < control->apBssids.size() && stream->staMac &&
            stream->staMac->IsAssociated() && stationReassociate[station] <= .5 &&
            ActiveApIndex(control, stream) != target)
            wardsChangingAssociation.insert(control->sensorWards.at(station));
    }
    // A shared ward phase cannot be retuned until its associated stations have
    // sent the disassociation frame over the old AP link.
    for (const auto& [ward, code] : control->wardCodes)
        if (!wardsChangingAssociation.contains(ward)) ApplyRis(control, ward, code);
    // Dynamic shadowing: key = station*1000 + group-local AP index, value = gain in dB.
    std::map<uint32_t,double> linkShadow;
    ParseWardMap(line,"link_shadowing_gain_db",linkShadow);
    for (const auto& [encoded, gainDb] : linkShadow)
    {
        const uint32_t station=encoded/1000, ap=encoded%1000;
        if (station>=control->receiver->byStation.size() || ap>=control->apSsids.size() || !std::isfinite(gainDb))
        { std::cerr << "Invalid link shadowing action\n"; std::exit(8); }
        const LinkKey key{station, static_cast<uint32_t>(control->receiver->byStation.size()+ap)};
        control->linkShadowDb[key]=gainDb;
        ApplyLink(control,key);
    }
    std::map<uint32_t,double> stationPower, stationEnabled;
    ParseWardMap(line,"station_tx_power_dbm",stationPower);
    ParseWardMap(line,"station_enabled",stationEnabled);
    std::set<uint32_t> reassociatedNow;
    for (auto* stream : control->streams)
        if (stream && stream->dsReleasePending && stream->staMac &&
            now - stream->dsReleaseSince >= stream->staMac->m_mbbReleaseTimeout)
        { ++stream->dsReleaseTimeouts; DsRelease(stream); }
    for (const auto& [station, flag] : stationReassociate)
    {
        // Watchdog action: restart this sensor's association. Do not flush ARP:
        // all APs are bridged into the same ESS/subnet, so the server's L2
        // identity remains stable across BSS changes and flushing only adds loss.
        if (flag <= .5 || station >= control->receiver->byStation.size()) continue;
        Stream* stream = control->receiver->byStation[station];
        if (!stream || !stream->staMac) continue;
        stream->staMac->NotifyChannelSwitching(0);
        ++stream->forcedReassociations;
        reassociatedNow.insert(station);
    }
    for (const auto& [station, apValue] : stationAp)
    {
        const auto ap = static_cast<uint32_t>(std::llround(apValue));
        if (station >= control->receiver->byStation.size() || ap >= control->apSsids.size())
        { std::cerr << "Invalid target AP association request\n"; std::exit(6); }
        Stream* stream = control->receiver->byStation[station];
        const auto actual = ActiveApIndex(control, stream);
        const bool retryExpired = stream->requestedAp == ap && actual != ap &&
                                  now - stream->handoverRequestTime >= std::max(2.0, 4.0 * control->period);
        if (actual != ap && (stream->requestedAp != ap || retryExpired) &&
            stream->associationManager && stream->staMac)
        {
            Life(stream, "controller_request", "actual=" + std::to_string(actual) + " target=" + std::to_string(ap) +
                 " sta_associated=" + std::to_string(stream->staMac->IsAssociated()) + " disassociation_pending=" +
                 std::to_string(stream->disassociationPending) + " retry_expired=" + std::to_string(retryExpired));
            if (ap >= control->apEnabled.size() || !control->apEnabled[ap])
            { Life(stream, "request_rejected", "target_off"); ++stream->handoverRejections; continue; }
            // Controller actions are refreshed at every epoch. If the station
            // is already scanning for this target, do not dispose/recreate its
            // association manager on each tick: doing so restarts the scan
            // before beacons/association responses can complete. Let the
            // in-flight request finish; permit retry only after a bounded time.
            const double roamRetryAfter = std::max(1.0, 3.0 * control->period);
            if (!stream->staMac->IsAssociated() && stream->requestedAp == ap &&
                now - stream->handoverRequestTime < roamRetryAfter)
            { Life(stream, "request_skipped", "inflight_unassociated"); continue; }
            // Make-before-break: never steer a station anywhere else while its old
            // AP still holds its AID (ns-3 aborts on a duplicate AID).
            if (stream->dsReleasePending) { ++stream->dsReleaseOnRetarget; DsRelease(stream); }
            std::ostringstream targetText; targetText << control->apBssids.at(ap);
            // Do not break a working association to a target this station has
            // never actually heard unless the same action has changed the shared
            // RIS configuration and the corresponding ns-3 path budget predicts
            // a decodable beacon. For 2.4 GHz OFDM beacons use a conservative
            // -82 dBm 6 Mb/s receiver sensitivity screening value.
            double predictedRxDbm = -std::numeric_limits<double>::infinity();
            const LinkKey link{station, static_cast<uint32_t>(control->receiver->byStation.size()+ap)};
            if (auto paths=control->linkLosses.find(link); paths!=control->linkLosses.end())
            {
                const uint32_t ward=control->sensorWards.at(station);
                const int code=control->wardCodes.contains(ward)?control->wardCodes.at(ward):-1;
                if(auto loss=paths->second.find(code); loss!=paths->second.end())
                    predictedRxDbm=control->powerDbm-loss->second+ShadowDb(control,link);
            }
            if (!stream->beaconBssids.contains(targetText.str()) && predictedRxDbm < -82.)
            {
                Life(stream, "request_rejected", "target_unheard");
                ++stream->handoverRejections;
                continue;
            }
            if (reassociatedNow.contains(station))
            {
                // The watchdog restarted this station's scan in the same control message.
                // Replacing the manager now aborted ns-3 (NS_ASSERT m_ptr in
                // WifiAssocManager::CanSetupMultiLink from EndScanning; core dumps 594639,
                // 601887, 602525: watchdog + handover for one station at t = 798 s). Retarget
                // the live manager instead: CanBeReturned() admits only the target BSSID.
                stream->associationManager->SetTargetBssid(control->apBssids.at(ap));
                stream->requestedAp = ap;
                stream->requestedBssid = control->apBssids.at(ap);
                stream->requestedApPredictedRxDbm = predictedRxDbm;
                ++stream->handoverRequests;
                stream->handoverRequestTime = now;
            }
            else
            {
                auto targetManager = CreateObject<TargetApAssocManager>();
                targetManager->SetTargetBssid(control->apBssids.at(ap));
                if (stream->staMac->IsAssociated() && stream->staMac->m_mbb)
                {
                    const auto seen = stream->beaconLastSeen.find(control->apBssids.at(ap));
                    const bool beaconVerified = seen != stream->beaconLastSeen.end() &&
                        now - seen->second.first <= stream->staMac->m_mbbVerifyAge &&
                        seen->second.second >= stream->staMac->m_mbbMinSnrDb;
                    const bool modelVerified = std::isfinite(stream->staMac->m_mbbMinPredictedRxDbm) &&
                        std::isfinite(predictedRxDbm) &&
                        predictedRxDbm >= stream->staMac->m_mbbMinPredictedRxDbm;
                    if (!beaconVerified && modelVerified) ++stream->mbbModelVerified;
                    const bool verified = beaconVerified || modelVerified;
                    if (stream->disassociationPending) { ++stream->handoverRejections; continue; }
                    if (verified)
                    {
                        stream->pendingAssociationManager = targetManager;
                        stream->pendingOldAp = control->apMacs.at(actual);
                        stream->pendingOldBssid = stream->staMac->GetBssid(0);
                        stream->disassociationPending = true;
                        stream->disassociationAcked = true; // no air ACK wait: DS release follows
                        stream->mbbDeferred = true;
                        stream->requestedAp = ap;
                        stream->requestedBssid = control->apBssids.at(ap);
                        stream->requestedApPredictedRxDbm = predictedRxDbm;
                        stream->pendingRoamWard = control->sensorWards.at(station);
                        control->pendingWardRoams[stream->pendingRoamWard].push_back(stream);
                        Simulator::Schedule(NanoSeconds(1), &CompleteWardRoams, control, stream->pendingRoamWard);
                        ++stream->mbbHandovers;
                        ++stream->handoverRequests;
                        stream->handoverRequestTime = now;
                        continue;
                    }
                    ++stream->mbbUnverifiedFallbacks; // unverified target: legacy path below
                }
                if (stream->staMac->IsAssociated())
                {
                    // Keep the current association alive until the old AP has
                    // acknowledged a real Disassociation frame. This releases
                    // its AID before the next association consumes one there.
                    if (stream->disassociationPending) { Life(stream, "request_rejected", "disassociation_pending"); ++stream->handoverRejections; continue; }
                    stream->pendingAssociationManager = targetManager;
                    if (!QueueDisassociation(stream, control->apMacs.at(actual)))
                    {
                        stream->pendingAssociationManager = nullptr;
                        ++stream->handoverRejections;
                        continue;
                    }
                    stream->requestedAp = ap;
                    stream->requestedBssid = control->apBssids.at(ap);
                    stream->requestedApPredictedRxDbm = predictedRxDbm;
                    stream->pendingRoamWard = control->sensorWards.at(station);
                    control->pendingWardRoams[stream->pendingRoamWard].push_back(stream);
                    ++stream->handoverRequests;
                    stream->handoverRequestTime = now;
                    continue;
                }
                // Initial association / already-disassociated recovery: use a
                // fresh target-only manager, while disposing pending scan events.
                Life(stream, "request_unassociated_recovery", "disassociation_pending=" + std::to_string(stream->disassociationPending));
                if (stream->associationManager) stream->associationManager->Dispose();
                stream->staMac->SetAssocManager(targetManager);
                stream->associationManager = targetManager;
                stream->requestedAp = ap;
                stream->requestedBssid = control->apBssids.at(ap);
                stream->requestedApPredictedRxDbm = predictedRxDbm;
                ++stream->handoverRequests;
                stream->handoverRequestTime = now;
            }
            // In ns-3.44 NotifyChannelSwitching() performs a real local
            // disassociation and restarts the standard scan/association state
            // machine. This is a break-before-make L2 handover; packet queues,
            // station object, IP address, socket, application and AoI stream live on.
            if (reassociatedNow.contains(station))
            {
                // The watchdog already initiated scanning in this control tick;
                // only retarget the live manager, avoiding duplicate scan events.
                continue;
            }
            stream->staMac->SetAttribute("ActiveProbing", BooleanValue(true));
            stream->staMac->NotifyChannelSwitching(0);
        }
    }
    for (const auto ward : wardsChangingAssociation)
    {
        if (const auto code = control->wardCodes.find(ward); code != control->wardCodes.end())
        {
            if (control->pendingWardRoams.contains(ward))
                control->pendingWardRisCodes[ward] = code->second;
            else
                ApplyRis(control, ward, code->second);
        }
    }
    std::map<uint32_t,double> apEnabledAction;
    ParseWardMap(line,"ap_enabled",apEnabledAction);
    for(const auto& [ap,value]:apEnabledAction)
    {
        if(ap>=control->apPhys.size() || !control->apPhys[ap])
        { std::cerr << "Invalid AP availability action\n"; std::exit(7); }
        const bool enabled=value>.5;
        if(enabled==control->apEnabled[ap]) continue;
        if (!enabled)
        {
            const bool releasingStation = std::any_of(control->streams.begin(), control->streams.end(),
                [&](const Stream* stream) {
                    return stream->disassociationPending && ActiveApIndex(control, stream) == ap;
                });
            if (releasingStation)
            {
                control->pendingApEnabled[ap] = false;
                continue;
            }
        }
        control->apEnabled[ap]=enabled;
        if(enabled) control->apPhys[ap]->ResumeFromSleep();
        else control->apPhys[ap]->SetSleepMode();
    }
    for (auto* stream: control->streams)
    {
        const double nextInterval=control->stationIntervals.count(stream->station)?
            std::clamp(control->stationIntervals[stream->station],.05,2.):
            (control->wardIntervals.count(stream->ward)?
             std::clamp(control->wardIntervals[stream->ward],.05,2.):stream->interval);
        bool reschedule=std::abs(stream->interval-nextInterval)>1e-9;
        stream->interval=nextInterval;
        const double threshold=control->stationSamplingThresholds.count(stream->station)
            ? std::clamp(control->stationSamplingThresholds[stream->station],0.,10.) : 0.;
        const double cooldown=control->stationSamplingCooldowns.count(stream->station)
            ? std::clamp(control->stationSamplingCooldowns[stream->station],.05,2.) : .05;
        if(std::abs(stream->adaptiveThreshold-threshold)>1e-9 ||
           std::abs(stream->adaptiveCooldown-cooldown)>1e-9) reschedule=true;
        stream->adaptiveThreshold=threshold;
        stream->adaptiveCooldown=cooldown;
        stream->packetCapPeriod=control->period;
        if (const auto service = stationServiceBps.find(stream->station); service != stationServiceBps.end())
        {
            if (!std::isfinite(service->second) || service->second < 0.)
            { std::cerr << "Invalid service rate\n"; std::exit(11); }
            stream->serviceBps = service->second;
            if (const auto limit = stationServiceQueueLimits.find(stream->station); limit != stationServiceQueueLimits.end())
            {
                if (!std::isfinite(limit->second) || limit->second < 1. || limit->second > 1000000. ||
                    std::floor(limit->second) != limit->second)
                { std::cerr << "Invalid service queue limit\n"; std::exit(11); }
                stream->serviceQueueLimit = static_cast<uint32_t>(limit->second);
            }
            if (!stream->serviceEnabled)
            {
                stream->serviceEnabled = true;
                // Python spends the credit of step [t, t+dt) inside that step, so the
                // first decision is at the controller message, not one quantum later.
                Simulator::ScheduleNow(&ServicePending, stream);
            }
        }
        const auto packetCap=stationPacketCaps.find(stream->station);
        if (packetCap!=stationPacketCaps.end() &&
            (!std::isfinite(packetCap->second) || packetCap->second<0. ||
             packetCap->second>1000000. || std::floor(packetCap->second)!=packetCap->second))
        { std::cerr << "Invalid patient packet cap action\n"; std::exit(9); }
        stream->packetCap=packetCap==stationPacketCaps.end() ? 0U :
            static_cast<uint32_t>(std::clamp(std::llround(packetCap->second),0LL,1000000LL));
        if (const auto priority=stationPriorityTids.find(stream->station);
            priority!=stationPriorityTids.end())
        {
            if (!std::isfinite(priority->second) || std::floor(priority->second)!=priority->second ||
                (priority->second!=0. && priority->second!=4. && priority->second!=6.))
            { std::cerr << "Invalid patient priority TID action\n"; std::exit(10); }
            SetSchedulingTid(stream, static_cast<uint8_t>(priority->second));
        }
        auto enabled=stationEnabled.find(stream->station);
        if (enabled!=stationEnabled.end() && (enabled->second>.5)!=stream->enabled)
        { stream->enabled=enabled->second>.5; reschedule=true; }
        // Sensor transmit power only: AP radios keep their configured power.
        auto power=stationPower.find(stream->station);
        if (power!=stationPower.end()) SetSensorPower(stream,std::clamp(power->second,0.0,20.0));
        else if (globalPower) SetSensorPower(stream,control->powerDbm);
        if (reschedule) ScheduleNextSend(control,stream);
    }
    Simulator::Schedule(Seconds(control->period),&ControllerTick,control);
}

int main(int argc, char** argv)
{
    std::string input, profile = "pi4", mode = "offline", eventPath;
    double duration = 8., interval = .05, powerDbm = 17., staggerFraction = .9;
    uint32_t seed = 1, bytes = 128, testDropFirst = 0;
    bool adaptiveBackpressure = false;
    int controlFd = -1;
    double controlInterval = 1., samplingQuantum = 0., nakagamiM = 0.;
    const char* arpPrefillEnv = std::getenv("HOSPITAL_PREFILL_SERVER_ARP");
    const bool prefillServerArp = arpPrefillEnv && std::string(arpPrefillEnv) == "1";
    CommandLine cli;
    cli.AddValue("input", "Geometry and path loss input", input);
    cli.AddValue("profile", "pi4 (2.4 GHz HT) or wifi6 (2.4 GHz HE)", profile);
    cli.AddValue("mode", "offline or realtime", mode);
    cli.AddValue("duration", "Traffic generation duration in seconds", duration);
    cli.AddValue("interval", "Per-station packet generation interval in seconds", interval);
    cli.AddValue("seed", "ns-3 seed", seed);
    cli.AddValue("bytes", "Application payload bytes", bytes);
    cli.AddValue("powerDbm", "Transmit power in dBm", powerDbm);
    cli.AddValue("eventFile", "Optional CSV with packet generation and server receive timestamps", eventPath);
    cli.AddValue("staggerFraction", "First-packet phase spread as a fraction of interval", staggerFraction);
    cli.AddValue("adaptiveBackpressure", "Keep one application packet pending until server delivery", adaptiveBackpressure);
    cli.AddValue("testDropFirst", "Regression only: drop this many first server arrivals per station", testDropFirst);
    cli.AddValue("controlFd", "Optional inherited local stream socket for persistent controller ticks", controlFd);
    cli.AddValue("controlInterval", "Controller feedback interval in seconds", controlInterval);
    cli.AddValue("samplingQuantum", "Optional adaptive-sampling decision grid; zero keeps continuous event timing", samplingQuantum);
    cli.AddValue("nakagamiM", "Optional Nakagami-m small-scale fading on every link (0 = off, historical)", nakagamiM);
    cli.Parse(argc, argv);
    if ((profile != "pi4" && profile != "wifi6") || (mode != "offline" && mode != "realtime")
        || duration <= 0 || interval <= 0 || bytes == 0 || seed == 0
        || staggerFraction < 0 || staggerFraction > 1 || controlInterval <= 0 || samplingQuantum < 0
        || (nakagamiM != 0. && nakagamiM < .5) || !std::isfinite(nakagamiM))
    {
        std::cerr << "Invalid validation parameters\n";
        return 2;
    }
    std::ifstream geometry(input);
    uint32_t stations, apCount;
    if (!(geometry >> stations >> apCount) || stations == 0 || apCount == 0 || apCount > 200)
    {
        std::cerr << "Invalid geometry header\n";
        return 2;
    }
    if (mode == "realtime")
    {
        GlobalValue::Bind("SimulatorImplementationType", StringValue("ns3::RealtimeSimulatorImpl"));
    }
    RngSeedManager::SetSeed(seed);
    NodeContainer sensors, aps, server, nodes;
    sensors.Create(stations);
    aps.Create(apCount);
    server.Create(1);
    nodes.Add(sensors);
    nodes.Add(aps);
    MobilityHelper mobility;
    mobility.SetMobilityModel("ns3::ConstantPositionMobilityModel");
    mobility.Install(nodes);
    std::vector<uint32_t> associated(stations), sensorEnabled(stations, 1), sensorWard(stations,0);
    std::vector<uint32_t> nodeWard(nodes.GetN(),0);
    std::vector<double> sensorIntervals(stations, interval);
    std::vector<double> sensorThresholds(stations, 0.), sensorCooldowns(stations, .05);
    std::vector<uint32_t> sensorPriorityTids(stations, 0);
    geometry.ignore(std::numeric_limits<std::streamsize>::max(), '\n');
    for (uint32_t id = 0; id < nodes.GetN(); ++id)
    {
        std::string line;
        if (!std::getline(geometry, line)) { std::cerr << "Missing node geometry\n"; return 2; }
        std::istringstream row(line);
        Vector position; uint32_t ap = 0; uint32_t enabled = 1; double sampleInterval = interval; uint32_t ward=0;
        double sampleThreshold=0., sampleCooldown=.05; uint32_t priorityTid=0;
        if (!(row >> position.x >> position.y >> position.z >> ap) || ap >= apCount)
        { std::cerr << "Invalid node geometry\n"; return 2; }
        row >> enabled; // Optional fifth field gates sensors whose modeled battery is depleted.
        row >> sampleInterval; // Optional sixth field applies ward-specific adaptive sampling.
        row >> ward; // Optional ward identifier enables a single shared ward RIS action.
        row >> sampleThreshold; // Optional initial AoI trigger threshold for adaptive sampling.
        row >> sampleCooldown; // Optional initial adaptive sampling cooldown.
        row >> priorityTid; // Optional initial EDCA TID from the exogenous priority class.
        nodes.Get(id)->GetObject<MobilityModel>()->SetPosition(position);
        nodeWard[id]=ward;
        if (id < stations)
        {
            associated[id] = ap; sensorEnabled[id] = enabled ? 1 : 0;
            if (sampleInterval > 0.) sensorIntervals[id] = sampleInterval;
            sensorThresholds[id] = std::max(0., sampleThreshold);
            sensorCooldowns[id] = std::clamp(sampleCooldown,.05,2.);
            if (priorityTid!=0 && priorityTid!=4 && priorityTid!=6)
            { std::cerr << "Invalid initial patient priority TID\n"; return 2; }
            sensorPriorityTids[id]=priorityTid;
            sensorWard[id]=ward;
        }
    }
    auto loss = CreateObject<MatrixPropagationLossModel>();
    loss->SetDefaultLoss(200.);
    std::map<LinkKey,std::map<int,double>> linkLosses;
    std::map<LinkKey,uint32_t> linkWards;
    std::string edgeLine;
    while (std::getline(geometry,edgeLine))
    {
        std::istringstream row(edgeLine); uint32_t source,target; double third,db; int code=-1;
        if (!(row>>source>>target>>third) || source>=nodes.GetN() || target>=nodes.GetN()) continue;
        if(row>>db) code=static_cast<int>(third); else db=third;
        const LinkKey key{source,target}; linkLosses[key][code]=db;
        if(source<stations && target>=stations && nodeWard[source]>0 && nodeWard[source]==nodeWard[target])
            linkWards[key]=nodeWard[source];
        if(code==-1) loss->SetLoss(nodes.Get(source)->GetObject<MobilityModel>(),
                                   nodes.Get(target)->GetObject<MobilityModel>(),db);
    }
    if (nakagamiM > 0.)
    {
        // Per-reception small-scale fading after the deterministic matrix loss,
        // moment-matched by the controller to the Python Rician K factor.
        auto fading = CreateObject<NakagamiPropagationLossModel>();
        fading->SetAttribute("m0", DoubleValue(nakagamiM));
        fading->SetAttribute("m1", DoubleValue(nakagamiM));
        fading->SetAttribute("m2", DoubleValue(nakagamiM));
        loss->SetNext(fading);
    }
    auto channel = CreateObject<YansWifiChannel>();
    channel->SetPropagationLossModel(loss);
    channel->SetPropagationDelayModel(CreateObject<ConstantSpeedPropagationDelayModel>());
    YansWifiPhyHelper phy;
    phy.SetChannel(channel);
    phy.Set("ChannelSettings", StringValue("{1, 20, BAND_2_4GHZ, 0}"));
    phy.Set("TxPowerStart", DoubleValue(powerDbm));
    phy.Set("TxPowerEnd", DoubleValue(powerDbm));
    phy.Set("TxPowerLevels", UintegerValue(1));
    WifiHelper wifi;
    wifi.SetStandard(profile == "wifi6" ? WIFI_STANDARD_80211ax : WIFI_STANDARD_80211n);
    const auto dataMode = profile == "wifi6" ? "HeMcs0" : "HtMcs0";
    wifi.SetRemoteStationManager("ns3::ConstantRateWifiManager", "DataMode", StringValue(dataMode),
                                 "ControlMode", StringValue("ErpOfdmRate6Mbps"));

    NodeContainer backhaul;
    backhaul.Add(aps);
    backhaul.Add(server);
    CsmaHelper wired;
    wired.SetChannelAttribute("DataRate", StringValue("100Mbps"));
    wired.SetChannelAttribute("Delay", TimeValue(MicroSeconds(50)));
    auto wiredDevices = wired.Install(backhaul);
    nodes.Add(server);
    InternetStackHelper internet;
    internet.Install(nodes);
    Ipv4AddressHelper addressing;
    Receiver receiver;
    receiver.associatedAp = associated;
    receiver.stationSinrSum.assign(stations, 0.);
    receiver.stationSinrSamples.assign(stations, 0);
    receiver.stationTidCounts.resize(stations);
    receiver.stationSignalDbmSum.assign(stations, 0.);
    receiver.stationSignalDbmMin.assign(stations, std::numeric_limits<double>::infinity());
    std::ofstream eventFile;
    if (!eventPath.empty())
    {
        eventFile.open(eventPath);
        g_lifeTag = eventPath.substr(eventPath.find_last_of('/') + 1);
        if (!eventFile)
        {
            std::cerr << "Cannot create packet event file\n";
            return 2;
        }
        eventFile << "event,station,sequence,generation_s,server_receive_s,age_s,tx_power_dbm\n";
    }
    std::vector<Ipv4Address> stationIp(stations);
    std::vector<Ptr<WifiPhy>> radioPhys;
    std::vector<Ptr<WifiNetDevice>> sensorDevices(stations);
    std::vector<Ssid> apSsids;
    std::vector<Mac48Address> apBssids;
    std::vector<Ptr<WifiPhy>> apPhys(apCount);
    std::vector<Ptr<ApWifiMac>> apMacs(apCount);
    const Ssid hospitalSsid("hospital-ess");
    BridgeHelper bridge;
    for (uint32_t ap = 0; ap < apCount; ++ap)
    {
        WifiMacHelper mac;
        mac.SetType("ns3::ApWifiMac", "Ssid", SsidValue(hospitalSsid));
        auto devices = wifi.Install(phy, mac, NodeContainer(aps.Get(ap)));
        auto apDevice = DynamicCast<WifiNetDevice>(devices.Get(0));
        apSsids.push_back(hospitalSsid);
        apBssids.push_back(Mac48Address::ConvertFrom(apDevice->GetAddress()));
        apPhys[ap]=apDevice->GetPhy();
        apMacs[ap]=DynamicCast<ApWifiMac>(apDevice->GetMac());
        if (apDevice && apDevice->GetPhy())
        {
            radioPhys.push_back(apDevice->GetPhy());
            apDevice->GetPhy()->TraceConnectWithoutContext("MonitorSnifferRx",
                MakeBoundCallback(&MonitorRxForAp, &receiver, ap));
        }
        NetDeviceContainer bridgePorts;
        bridgePorts.Add(apDevice);
        bridgePorts.Add(wiredDevices.Get(ap));
        bridge.Install(aps.Get(ap), bridgePorts);
    }
    // One extended service set and one bridged IPv4 subnet keep each sensor's
    // address, UDP socket, ARP identity, and server route stable across AP moves.
    WifiMacHelper staMacHelper;
    staMacHelper.SetType("ns3::HospitalStaWifiMac", "Ssid", SsidValue(hospitalSsid),
                         "ActiveProbing", BooleanValue(false));
    NetDeviceContainer stationWifiDevices;
    for (uint32_t id = 0; id < stations; ++id)
    {
        auto devices = wifi.Install(phy, staMacHelper, NodeContainer(sensors.Get(id)));
        auto sensorDevice = DynamicCast<WifiNetDevice>(devices.Get(0));
        sensorDevices[id] = sensorDevice;
        stationWifiDevices.Add(sensorDevice);
        receiver.stationByMac[Mac48Address::ConvertFrom(sensorDevice->GetAddress())] = id;
        radioPhys.push_back(sensorDevice->GetPhy());
        auto manager = sensorDevice->GetRemoteStationManager();
        manager->TraceConnectWithoutContext("MacTxDataFailed", MakeCallback(&Receiver::DataFailed, &receiver));
        manager->TraceConnectWithoutContext("MacTxFinalDataFailed", MakeCallback(&Receiver::FinalFailure, &receiver));
    }
    NetDeviceContainer serverLanDevice;
    serverLanDevice.Add(wiredDevices.Get(apCount));
    addressing.SetBase("10.41.0.0", "255.255.0.0");
    auto serverInterfaces = addressing.Assign(serverLanDevice);
    const auto serverIp = serverInterfaces.GetAddress(0);
    auto stationInterfaces = addressing.Assign(stationWifiDevices);
    // Optional managed-network configuration for controlled tests: pre-provision
    // each sensor's fixed central-server neighbor. It removes dynamic ARP startup
    // loss without changing packet timing/count, radio settings, or default behavior.
    if (prefillServerArp)
    {
        const Address serverMac = wiredDevices.Get(apCount)->GetAddress();
        for (uint32_t id = 0; id < stations; ++id)
        {
            auto ipv4 = sensors.Get(id)->GetObject<Ipv4L3Protocol>();
            const int32_t interface = ipv4->GetInterfaceForDevice(sensorDevices[id]);
            if (interface < 0)
            {
                std::cerr << "Cannot locate sensor IPv4 interface for ARP prefill\n";
                return 8;
            }
            auto arp = ipv4->GetInterface(static_cast<uint32_t>(interface))->GetArpCache();
            if (!arp)
            {
                std::cerr << "Sensor IPv4 interface has no ARP cache\n";
                return 8;
            }
            auto entry = arp->Lookup(serverIp);
            if (!entry) entry = arp->Add(serverIp);
            entry->SetMacAddress(serverMac);
            entry->MarkAutoGenerated();
        }
        g_prefillServerArp=true; g_serverIp=serverIp; g_serverMac=serverMac;
    }
    std::vector<Ptr<TargetApAssocManager>> targetManagers(stations);
    for (uint32_t id = 0; id < stations; ++id)
    {
        stationIp[id] = stationInterfaces.GetAddress(id);
        auto sta = DynamicCast<StaWifiMac>(sensorDevices[id]->GetMac());
        auto targetManager = CreateObject<TargetApAssocManager>();
        targetManager->SetTargetBssid(apBssids.at(associated[id]));
        sta->SetAssocManager(targetManager);
        targetManagers[id] = targetManager;
    }
    const auto udp = TypeId::LookupByName("ns3::UdpSocketFactory");
    auto sink = Socket::CreateSocket(server.Get(0), udp);
    sink->Bind(InetSocketAddress(Ipv4Address::GetAny(), 9000));
    sink->SetRecvCallback(MakeCallback(&Receiver::Receive, &receiver));
    for (uint32_t id = 0; id < stations; ++id)
    {
        auto sender = Socket::CreateSocket(sensors.Get(id), udp);
        sender->Bind(InetSocketAddress(stationIp[id], 0));
        sender->Connect(InetSocketAddress(serverIp, 9000));
        auto& stream = receiver.streams[stationIp[id].Get()];
        stream.station = id;
        stream.ward = sensorWard[id];
        stream.owner = controlFd >= 0 ? &receiver : nullptr;
        stream.eventFile = eventPath.empty() ? nullptr : &eventFile;
        stream.sender = sender;
        stream.priorityTid = static_cast<uint8_t>(sensorPriorityTids[id]);
        SetSchedulingTid(&stream, stream.priorityTid);
        stream.interval = sensorIntervals[id];
        stream.samplingQuantum = samplingQuantum;
        stream.adaptiveThreshold = sensorThresholds[id];
        stream.adaptiveCooldown = sensorCooldowns[id];
        stream.adaptiveBackpressure = adaptiveBackpressure;
        stream.testDropRemaining = testDropFirst;
        stream.txPowerDbm = powerDbm;
        stream.generationStop = 1. + duration;
        stream.enabled = sensorEnabled[id] != 0;
        stream.nominalPowerW = std::pow(10., (powerDbm - 30.) / 10.);
        if (auto device = sensorDevices[id])
        {
            Stream* bound = &stream;
            stream.phy = device->GetPhy();
            stream.phy->TraceConnectWithoutContext("PhyTxPsduBegin", MakeBoundCallback(&SensorPsduTx, bound));
            auto manager = device->GetRemoteStationManager();
            manager->TraceConnectWithoutContext("MacTxDataFailed", MakeBoundCallback(&SensorMacFailed, bound));
            manager->TraceConnectWithoutContext("MacTxFinalDataFailed", MakeBoundCallback(&SensorMacFinalFailed, bound));
            auto staMac = DynamicCast<HospitalStaWifiMac>(device->GetMac());
            stream.staMac = staMac;
            stream.associationManager = targetManagers[id];
            stream.ipv4 = sensors.Get(id)->GetObject<Ipv4L3Protocol>();
            if (staMac)
            {
                for (const auto ac : {AC_BE, AC_BK, AC_VI, AC_VO})
                    staMac->GetQosTxop(ac)->GetBaManager()->TraceConnectWithoutContext(
                        "AgreementState", MakeBoundCallback(&SensorBaAgreementState, bound));
                staMac->TraceConnectWithoutContext("Assoc", MakeBoundCallback(&SensorAssoc, bound));
                staMac->TraceConnectWithoutContext("DeAssoc", MakeBoundCallback(&SensorDeAssoc, bound));
                staMac->TraceConnectWithoutContext("ReceivedBeaconInfo", MakeBoundCallback(&SensorBeaconInfo, bound));
                staMac->TraceConnectWithoutContext("AckedMpdu", MakeBoundCallback(&SensorManagementMpduAcked, bound));
            }
            if (auto arp = sensors.Get(id)->GetObject<ArpL3Protocol>())
                arp->TraceConnectWithoutContext("Drop", MakeBoundCallback(&SensorArpDropped, bound));
            if (g_prefillServerArp)
            {
                auto sensorIp = sensors.Get(id)->GetObject<Ipv4L3Protocol>();
                const int32_t iface = sensorIp ? sensorIp->GetInterfaceForDevice(device) : -1;
                if (iface >= 0) stream.arpCache = sensorIp->GetInterface(static_cast<uint32_t>(iface))->GetArpCache();
            }
            if (auto ip = sensors.Get(id)->GetObject<Ipv4L3Protocol>())
                ip->TraceConnectWithoutContext("Drop", MakeBoundCallback(&SensorIpDropped, bound));
            stream.queue = device->GetMac()->GetTxopQueue(QosUtilsMapTidToAc(stream.priorityTid));
            if (stream.queue)
            {
                stream.queue->TraceConnectWithoutContext("Expired", MakeBoundCallback(&SensorQueueExpired, bound));
                stream.queue->TraceConnectWithoutContext("Drop", MakeBoundCallback(&SensorQueueDropped, bound));
            }
        }
        receiver.byStation.resize(stations, nullptr);
        receiver.byStation[id] = &stream;
        if (sensorEnabled[id])
        {
            const double stationInterval = sensorIntervals[id];
            const double phase=staggerFraction*stationInterval*id/stations;
            stream.lastSampleTime=1.+phase-stationInterval;
            stream.nextSampleTime=1.+phase;
            stream.timerDue=1.+phase;
            stream.gridOffset=samplingQuantum>0. ? std::fmod(phase,samplingQuantum) : 0.;
            stream.nextSend = Simulator::Schedule(Seconds(1. + phase),
                                                   &Send, sender, &stream, bytes);
        }
    }
    ControlTick control;
    if (controlFd >= 0) std::signal(SIGPIPE, SIG_IGN);
    control.receiver=&receiver; control.phys=radioPhys; control.fd=controlFd;
    control.period=controlInterval; control.interval=interval; control.powerDbm=powerDbm;
    control.staggerFraction=staggerFraction; control.bytes=bytes;
    control.linkLosses=linkLosses; control.linkWards=linkWards; control.propagation=loss;
    for(uint32_t id=0;id<nodes.GetN();++id)control.nodes.push_back(nodes.Get(id));
    control.sensorWards=sensorWard;
    control.apSsids=apSsids; control.apBssids=apBssids;
    control.apPhys=apPhys; control.apMacs=apMacs; control.apEnabled.assign(apCount,true);
    for (auto& [address, stream]: receiver.streams)
    { control.streams.push_back(&stream); stream.control=&control; }
    if (controlFd >= 0)
        Simulator::Schedule(Seconds(1. + controlInterval),&ControllerTick,&control);
    const double stop = 1. + duration + .25;
    Simulator::Stop(Seconds(stop));
    Simulator::Run();
    uint64_t sent = 0, received = 0;
    double ageIntegral = 0., delay = 0.;
    for (const auto& [address, stream] : receiver.streams)
    {
        sent += stream.sent;
        received += stream.received;
        delay += stream.delaySum;
        const double elapsed = stop - stream.lastEvent;
        ageIntegral += stream.integral + elapsed * (stream.lastEvent - stream.lastGeneration + elapsed / 2);
    }
    std::cout << std::setprecision(10)
              << "{\"ns3_version\":\"3.44\",\"profile\":\"" << profile
              << "\",\"server_arp_prefilled\":" << (prefillServerArp ? "true" : "false")
              << ",\"stations\":" << stations << ",\"aps\":" << apCount
              << ",\"generated\":" << sent << ",\"received\":" << received
              << ",\"pdr\":" << static_cast<double>(received) / std::max<uint64_t>(sent, 1)
              << ",\"goodput_bps\":" << static_cast<double>(received) * bytes * 8 / (stop - 1.)
              << ",\"mean_aoi_s\":" << ageIntegral / (stations * (stop - 1.))
              << ",\"mean_delay_s\":";
    if (received) std::cout << delay / received;
    else std::cout << "null";
    std::cout << ",\"mac_failed_data_attempts\":" << receiver.failedAttempts
              << ",\"mac_final_data_failures\":" << receiver.finalFailures
              << ",\"missing_ba_delba_responses\":" << hospital_missing_ba_delba_count()
              << ",\"orphaned_mpdu_releases\":" << hospital_orphaned_mpdu_release_count()
          << ",\"pending_ba_unblocks\":" << hospital_pending_ba_unblock_count()
              << ",\"test_injected_drops\":" << receiver.testInjectedDrops
              << ",\"mean_rx_sinr_linear\":";
    if (receiver.sinrSamples) std::cout << receiver.sinrLinearSum / receiver.sinrSamples;
    else std::cout << "null";
    std::cout << ",\"rx_sinr_samples\":" << receiver.sinrSamples
              << ",\"per_station_sinr\":[";
    for (uint32_t id = 0; id < stations; ++id)
    {
        if (id) std::cout << ',';
        std::cout << "{\"station\":" << id << ",\"samples\":"
                  << receiver.stationSinrSamples[id] << ",\"mean_linear\":";
        if (receiver.stationSinrSamples[id])
            std::cout << receiver.stationSinrSum[id] / receiver.stationSinrSamples[id];
        else
            std::cout << "null";
        std::cout << '}';
    }
    std::cout << "],\"ap_tx_power_dbm\":[";
    for (uint32_t ap = 0; ap < apCount; ++ap)
    {
        Ptr<WifiNetDevice> device;
        for (uint32_t d = 0; d < aps.Get(ap)->GetNDevices() && !device; ++d)
            device = DynamicCast<WifiNetDevice>(aps.Get(ap)->GetDevice(d));
        if (ap) std::cout << ',';
        if (device && device->GetPhy()) std::cout << device->GetPhy()->GetTxPowerStart();
        else std::cout << "null";
    }
    std::cout << "],\"per_station_radio\":[";
    for (uint32_t id = 0; id < stations; ++id)
    {
        const Stream* st = receiver.byStation[id];
        if (id) std::cout << ',';
        std::cout << "{\"station\":" << id << ",\"generated\":" << st->sent << ",\"received\":" << st->received
                  << ",\"application_pending_packets\":" << st->applicationPending.size()
                  << ",\"application_submitted\":" << st->applicationSubmitted
                  << ",\"packet_cap_drops\":" << st->packetCapDropped
                  << ",\"packet_cap\":" << st->packetCap
                  << ",\"service_bps\":" << st->serviceBps
                  << ",\"service_credit_bits\":" << st->serviceCreditBits
                  << ",\"service_queue_dropped\":" << st->serviceQueueDropped
                  << ",\"service_superseded\":" << st->serviceSuperseded
                  << ",\"aoi_integral_s2\":" << AoiIntegralTo(st, stop)
                  << ",\"peak_age_s\":" << std::max(st->peakAge, stop - st->lastGeneration) << ",\"delay_sum_s\":" << st->delaySum
                  << ",\"ap_index\":";
        const auto actualAp = ActiveApIndex(&control, st);
        if (actualAp == std::numeric_limits<uint32_t>::max()) std::cout << "null";
        else std::cout << actualAp;
        std::cout
                  << ",\"data_mpdu_tx\":" << st->dataMpduTx << ",\"data_mpdu_retries\":" << st->dataMpduRetries
                  << ",\"other_frames_tx\":" << st->otherFramesTx << ",\"tx_power_ratio_sum\":" << st->txPowerRatioSum
                  << ",\"mac_failed\":" << st->macFailed << ",\"mac_final_failed\":" << st->macFinalFailed
                  << ",\"queue_expired\":" << st->queueExpired << ",\"queue_dropped\":" << st->queueDropped
                  << ",\"arp_dropped\":" << st->arpDropped << ",\"ip_dropped\":" << st->ipDropped
                  << ",\"forced_reassociations\":" << st->forcedReassociations
                  << ",\"assoc_events\":" << st->assocEvents << ",\"deassoc_events\":" << st->deassocEvents
                  << ",\"handover_requests\":" << st->handoverRequests
                  << ",\"handover_confirmations\":" << st->handoverConfirmations
                  << ",\"handover_rejections\":" << st->handoverRejections
                  << ",\"disassociation_frames_acked\":" << st->disassociationFramesAcked
                  << ",\"old_ap_association_releases\":" << st->oldApAssociationReleases
                  << ",\"handover_request_time_s\":" << st->handoverRequestTime
                  << ",\"last_association_time_s\":" << st->lastAssociationTime
                  << ",\"last_deassociation_time_s\":" << st->lastDeassociationTime
                  << ",\"last_handover_time_s\":" << st->lastHandoverTime
                  << ",\"beacon_info_frames\":" << st->beaconInfoFrames
                  << ",\"requested_ap_beacon_frames\":" << st->requestedApBeaconFrames
                  << ",\"requested_ap_index\":";
        if(st->requestedAp==std::numeric_limits<uint32_t>::max()) std::cout << "null";
        else std::cout << st->requestedAp;
        std::cout << '}';
    }
    std::cout << "]}\n";
    Simulator::Destroy();
}
