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

#include "sequence_window.hpp"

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
struct PendingSample { uint32_t sequence; double generation; Ptr<Packet> packet; bool submitted{false}; double expiresAt{std::numeric_limits<double>::infinity()}; };
struct Stream
{
    uint32_t sent{0}, received{0};
    uint32_t nextSequence{0}; // independent of generated-count bookkeeping for wrap regressions
    uint32_t station{0};
    double lastGeneration{1.}, lastEvent{1.}, integral{0.}, delaySum{0.};
    // Duplicate suppression is bounded and wrap-safe; a stale copy older than
    // the window is rejected even after it leaves the recent set.
    SequenceWindow sequences{2048};
    uint64_t duplicatePackets{0}, duplicateStalePackets{0},
             redundantCopiesSubmitted{0}, redundantCopiesSkipped{0}, redundantCopySendErrors{0};
    std::ofstream* eventFile{nullptr};
    Ptr<Socket> sender;
    Ptr<Socket> redundantSender;
    Ptr<StaWifiMac> redundantStaMac;
    Ptr<WifiPhy> redundantPhy;
    Ptr<ArpCache> redundantArpCache;
    Ptr<TargetApAssocManager> redundantAssociationManager;
    Mac48Address redundantAssociatedBssid;
    bool redundantHasAssociation{false};
    bool redundantRetargetPending{false};
    uint64_t backupAssocEvents{0}, backupDeassocEvents{0}, backupReselections{0};
    bool duplicateUplink{false};
    bool failoverUplink{false};
    bool failoverActive{false};
    double primaryRecoveredSince{-1.};
    double failoverActivatedAt{-1.};
    double lastPrimaryDelivery{1.};
    double lastBackupDelivery{1.};
    double lastPrimaryProbeAt{-std::numeric_limits<double>::infinity()};
    std::map<uint32_t,double> primaryOutstanding;
    std::map<uint32_t,double> backupOutstanding;
    uint64_t primaryReceipts{0}, backupReceipts{0}, primaryProbeSubmitted{0};
    uint64_t primarySendErrors{0}, backupSendErrors{0};
    uint64_t primaryMacFailed{0}, backupMacFailed{0}, primaryMacFinalFailed{0}, backupMacFinalFailed{0};
    uint64_t failoverSwitches{0};
    uint64_t failoverPacketsSent{0};
    uint64_t class3Recoveries{0}, class3Consecutive{0};
    double lastClass3RecoveryAt{-10.};
    uint32_t redundantAp{std::numeric_limits<uint32_t>::max()};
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
    double pendingLifetimeS{0.}; // zero explicitly reproduces historical unbounded retention
    uint64_t applicationExpired{0}, expiredLateReceived{0}, applicationRetryAttempts{0}, applicationRetrySubmitted{0}, applicationSendErrors{0};
    std::set<uint32_t> expiredSequences;
    uint32_t testDropRemaining{0};
    uint32_t testReplayAfterUnique{0};
    Ptr<Packet> testReplayPacket;
    bool testReplayScheduled{false};
    uint32_t testReplayPrimarySent{0}, testReplayBackupSent{0};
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
    uint64_t primaryDataMpduTx{0}, backupDataMpduTx{0}, primaryDataMpduRetries{0}, backupDataMpduRetries{0};
    double txPowerRatioSum{0.}, primaryTxPowerRatioSum{0.}, backupTxPowerRatioSum{0.};
    double primaryTxPowerDbm{17.}, backupTxPowerDbm{17.};
    double nominalPowerW{0.05};
    struct PhyStateDurations {
        double idle{0.}, ccaBusy{0.}, tx{0.}, rx{0.}, switching{0.}, sleep{0.}, off{0.};
        double lastEnd{0.};
        void add(double start, double dur, WifiPhyState state) {
            if (dur <= 0.) return;
            const double end = start + dur;
            if (end > lastEnd) lastEnd = end;
            switch (state) {
                case WifiPhyState::IDLE: idle += dur; break;
                case WifiPhyState::CCA_BUSY: ccaBusy += dur; break;
                case WifiPhyState::TX: tx += dur; break;
                case WifiPhyState::RX: rx += dur; break;
                case WifiPhyState::SWITCHING: switching += dur; break;
                case WifiPhyState::SLEEP: sleep += dur; break;
                case WifiPhyState::OFF: off += dur; break;
            }
        }
        void writeJson(std::ostream& out, double stop, WifiPhyState finalState) const {
            PhyStateDurations copy = *this;
            if (stop > copy.lastEnd) copy.add(copy.lastEnd, stop - copy.lastEnd, finalState);
            const double total = copy.idle + copy.ccaBusy + copy.tx + copy.rx +
                                 copy.switching + copy.sleep + copy.off;
            out << "{\"idle\":" << copy.idle << ",\"cca_busy\":" << copy.ccaBusy
                << ",\"tx\":" << copy.tx << ",\"rx\":" << copy.rx
                << ",\"switching\":" << copy.switching << ",\"sleep\":" << copy.sleep
                << ",\"off\":" << copy.off << ",\"total\":" << total << "}";
        }
    };
    PhyStateDurations primaryPhyState, backupPhyState;
    uint32_t designatedPrimaryAp{std::numeric_limits<uint32_t>::max()};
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
    Ptr<WifiMacQueue> redundantQueue;
    Ptr<WifiPhy> phy;
    Mac48Address associatedBssid;
    bool hasAssociation{false};
};

uint32_t MacQueuePackets(const Stream* stream)
{
    if (!stream) return 0;
    return (stream->queue ? stream->queue->GetNPackets() : 0) +
           (stream->redundantQueue ? stream->redundantQueue->GetNPackets() : 0);
}

double AlignAdaptiveSampleTime(const Stream* stream, double due)
{
    if (!stream || stream->adaptiveThreshold <= 0. || stream->samplingQuantum <= 0.)
        return due;
    const double epoch = 1.0 + stream->gridOffset; // packet-time origin + sensor phase
    const double ticks = std::ceil((due - epoch - 1e-10) / stream->samplingQuantum);
    return std::max(due, epoch + std::max(0.0, ticks) * stream->samplingQuantum);
}

void WriteEvent(Stream* stream, const char* event, uint32_t sequence, double generation,
                double serverReceive, double age, double txPower, double eventTime,
                int leg = -1, int apIndex = -1, const std::string& detail = "")
{
    if (!stream || !stream->eventFile) return;
    auto& file = *stream->eventFile;
    file << event << ',' << stream->station << ',' << sequence << ',' << std::setprecision(12);
    if (std::isnan(generation)) file << ',';
    else file << generation << ',';
    if (std::isnan(serverReceive)) file << ',';
    else file << serverReceive << ',';
    if (std::isnan(age)) file << ',';
    else file << age << ',';
    file << txPower << ',' << eventTime << ',' << leg << ',' << apIndex << ',' << detail << '\n';
}

// Opt-in passive path diagnostics; disabled unless an explicit output prefix is set.
void DeliveryTrace(const char* stage, Ptr<const Packet> packet, int leg=-1, int value=0)
{
    const char* prefix=std::getenv("HOSPITAL_DELIVERY_TRACE");
    if (!prefix) return;
    static std::ofstream trace(std::string(prefix)+"-"+std::to_string(::getpid())+".jsonl");
    trace << std::setprecision(12) << "{\"time_s\":" << Simulator::Now().GetSeconds()
          << ",\"stage\":\"" << stage << "\",\"uid\":" << packet->GetUid()
          << ",\"leg\":" << leg << ",\"value\":" << value << "}\n";
}
bool DeliveryTarget(const Stream* stream)
{
    if (!stream || !std::getenv("HOSPITAL_DELIVERY_TRACE")) return false;
    static const auto filter = []() {
        std::pair<bool, std::set<uint32_t>> cfg{false, {}};
        const char* raw = std::getenv("HOSPITAL_DELIVERY_TRACE_STATIONS");
        if (!raw || !*raw) return cfg;
        std::string text(raw);
        if (text == "all" || text == "*") { cfg.first = true; return cfg; }
        std::stringstream ss(text);
        std::string tok;
        while (std::getline(ss, tok, ',')) {
            if (!tok.empty()) cfg.second.insert(static_cast<uint32_t>(std::stoul(tok)));
        }
        cfg.first = true;
        return cfg;
    }();
    if (!filter.first) return stream->ward==11 && stream->station==38;
    return filter.second.empty() || filter.second.contains(stream->station);
}
void DeliveryMac(Stream* stream, int leg, const char* stage, Ptr<const Packet> packet)
{ if (DeliveryTarget(stream)) DeliveryTrace(stage,packet,leg); }
void DeliveryIp(Stream* stream, Ptr<const Packet> packet, Ptr<Ipv4>, uint32_t iface)
{ if (DeliveryTarget(stream)) DeliveryTrace("ip_tx",packet,iface); }
void DeliveryAp(uint32_t ap, Ptr<const Packet> packet)
{ DeliveryTrace("ap_mac_rx",packet,ap); }
int DeliverySend(Stream* stream, Ptr<Socket> socket, Ptr<Packet> packet, int leg)
{
    const int result=socket->Send(packet);
    if (stream->failoverUplink) {
        if (result < 0) {
            if (leg == 0) ++stream->primarySendErrors;
            else ++stream->backupSendErrors;
        } else if (leg == 0) {
            SeqTsHeader header; packet->PeekHeader(header);
            stream->primaryOutstanding.emplace(header.GetSeq(), Simulator::Now().GetSeconds());
            if (stream->primaryOutstanding.size()>2048) stream->primaryOutstanding.erase(stream->primaryOutstanding.begin());
        } else {
            SeqTsHeader header; packet->PeekHeader(header);
            stream->backupOutstanding.emplace(header.GetSeq(), Simulator::Now().GetSeconds());
            if (stream->backupOutstanding.size()>2048) stream->backupOutstanding.erase(stream->backupOutstanding.begin());
        }
    }
    if (DeliveryTarget(stream)) {
        DeliveryTrace("socket",packet,leg,result);
        SeqTsHeader header; packet->PeekHeader(header);
        DeliveryTrace("sequence",packet,leg,header.GetSeq());
        DeliveryTrace("associated",packet,leg,leg==0 ? stream->staMac->IsAssociated() : stream->redundantStaMac->IsAssociated());
    }
    return result;
}

void ExpireAdaptivePending(Stream* stream, double now);
void ProvisionServerArp(Stream* stream);
void TestReplayOldPacket(Stream* stream);

struct Receiver
{
    std::map<uint32_t, Stream> streams;
    std::map<uint32_t, Stream*> aliases;
    std::map<Mac48Address, uint32_t> stationByMac;
    std::set<Mac48Address> redundantMacs;
    std::vector<uint32_t> redundantApByStation;
    std::vector<uint32_t> associatedAp;
    std::vector<Mac48Address> apBssidsForMonitor;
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
            auto primary = streams.find(source);
            Stream* target = primary != streams.end() ? &primary->second : aliases.at(source);
            auto& stream = *target;
            SeqTsHeader header;
            if (DeliveryTarget(&stream)) DeliveryTrace("server",packet);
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
            const double now = Simulator::Now().GetSeconds();
            const bool fromPrimary = primary != streams.end();
            if (DeliveryTarget(&stream))
                DeliveryTrace("server_rx", packet, fromPrimary ? 0 : 1, header.GetSeq());
            int receiptAp = -1;
            if (fromPrimary) {
                ++stream.primaryReceipts;
                stream.lastPrimaryDelivery = now;
                stream.primaryOutstanding.erase(stream.primaryOutstanding.begin(),
                    stream.primaryOutstanding.upper_bound(header.GetSeq()));
                if (stream.station < associatedAp.size())
                    receiptAp = static_cast<int>(associatedAp[stream.station]);
            } else {
                ++stream.backupReceipts;
                stream.lastBackupDelivery = now;
                stream.backupOutstanding.erase(stream.backupOutstanding.begin(),
                    stream.backupOutstanding.upper_bound(header.GetSeq()));
                if (stream.station < redundantApByStation.size() &&
                    redundantApByStation[stream.station] < 0xffffffffu)
                    receiptAp = static_cast<int>(redundantApByStation[stream.station]);
            }
            const bool fresh = stream.sequences.insert(header.GetSeq());
            if (!fresh)
            {
                ++stream.duplicatePackets;
                if (DeliveryTarget(&stream))
                    DeliveryTrace("server_dup", packet, fromPrimary ? 0 : 1, header.GetSeq());
                const int32_t diff = static_cast<int32_t>(header.GetSeq() - stream.sequences.highest());
                if (diff <= -2048) ++stream.duplicateStalePackets;
                WriteEvent(&stream, "duplicate_received", header.GetSeq(), header.GetTs().GetSeconds(),
                           now, std::numeric_limits<double>::quiet_NaN(), stream.txPowerDbm, now,
                           fromPrimary ? 0 : 1, receiptAp, "duplicate_or_stale");
                continue;
            }
            const double elapsed = now - stream.lastEvent;
            const double generation = header.GetTs().GetSeconds();
            ExpireAdaptivePending(&stream, now);
            const auto delivered = header.GetSeq();
            if (stream.expiredSequences.erase(delivered)) ++stream.expiredLateReceived;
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
            WriteEvent(&stream, "received", header.GetSeq(), generation, now, now - generation,
                       stream.txPowerDbm, now, fromPrimary ? 0 : 1, receiptAp,
                       fromPrimary ? "primary" : "backup");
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
            if (fromPrimary) stream.class3Consecutive = 0;
            if (stream.testReplayAfterUnique && !stream.testReplayScheduled &&
                stream.received >= stream.testReplayAfterUnique && stream.testReplayPacket)
            {
                stream.testReplayScheduled = true;
                Simulator::Schedule(MilliSeconds(1), &TestReplayOldPacket, &stream);
            }
        }
    }
};

void TestReplayOldPacket(Stream* stream)
{
    if (!stream || !stream->testReplayPacket) return;
    ProvisionServerArp(stream);
    if (stream->sender && DeliverySend(stream, stream->sender, stream->testReplayPacket->Copy(), 0) >= 0)
        ++stream->testReplayPrimarySent;
    if (stream->redundantSender && DeliverySend(stream, stream->redundantSender,
                                               stream->testReplayPacket->Copy(), 1) >= 0)
        ++stream->testReplayBackupSent;
}

void MonitorRxForAp(Receiver* receiver, uint32_t ap, Ptr<const Packet> packet, uint16_t,
                    WifiTxVector, MpduInfo, SignalNoiseDbm signalNoise, uint16_t)
{
    // MonitorSnifferRx observes overheard management/control frames too.
    // Count only decodable sensor uplink data frames at their associated AP.
    WifiMacHeader header;
    if (!packet->PeekHeader(header) || !header.IsData()) return;
    auto source = receiver->stationByMac.find(header.GetAddr2());
    if (source == receiver->stationByMac.end() || source->second >= receiver->associatedAp.size()) return;
    const auto mac = header.GetAddr2();
    const bool redundant = receiver->redundantMacs.contains(mac);
    if (redundant) {
        if (source->second >= receiver->redundantApByStation.size() ||
            receiver->redundantApByStation[source->second] != ap) return;
        const auto* stream = source->second < receiver->byStation.size()
            ? receiver->byStation[source->second] : nullptr;
        if (!stream || !stream->redundantHasAssociation ||
            stream->redundantAssociatedBssid != receiver->apBssidsForMonitor.at(ap)) return;
    } else if (receiver->associatedAp[source->second] != ap) return;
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

// Per-sensor trace sinks. Bound to the Stream of the sensor that owns the device.
void SensorPsduTx(Stream* stream, int leg, WifiConstPsduMap psduMap, WifiTxVector, double txPowerW)
{
    for (const auto& [staId, psdu] : psduMap)
    {
        for (std::size_t i = 0; i < psdu->GetNMpdus(); ++i)
        {
            const auto& header = psdu->GetHeader(i);
            if (header.IsData())
            {
                if (DeliveryTarget(stream)) DeliveryTrace("phy_tx",psdu->GetPayload(i),leg,header.GetSequenceNumber());
                ++stream->dataMpduTx;
                if (leg==0) ++stream->primaryDataMpduTx; else ++stream->backupDataMpduTx;
                if (header.IsRetry()) {
                    ++stream->dataMpduRetries;
                    if (leg==0) ++stream->primaryDataMpduRetries; else ++stream->backupDataMpduRetries;
                }
                const double ratio = txPowerW / std::max(stream->nominalPowerW, 1e-30);
                stream->txPowerRatioSum += ratio;
                if (leg == 0) stream->primaryTxPowerRatioSum += ratio;
                else stream->backupTxPowerRatioSum += ratio;
            }
            else ++stream->otherFramesTx;
        }
    }
}
void SensorPhyState(Stream* stream, int leg, Time start, Time duration, WifiPhyState state)
{
    if (!stream) return;
    if (leg == 0) stream->primaryPhyState.add(start.GetSeconds(), duration.GetSeconds(), state);
    else stream->backupPhyState.add(start.GetSeconds(), duration.GetSeconds(), state);
}

bool g_icuClass3Recovery = false;
void CheckClass3Recovery(Stream* stream);
void SensorMacFailed(Stream* stream, int leg, Mac48Address)
{
    ++stream->macFailed;
    if (leg==0) {
        ++stream->primaryMacFailed;
        if (g_icuClass3Recovery && stream->failoverUplink && stream->staMac && stream->control)
            Simulator::ScheduleNow(&CheckClass3Recovery, stream);
    } else ++stream->backupMacFailed;
}
void SensorMacFinalFailed(Stream* stream, int leg, Mac48Address)
{
    ++stream->macFinalFailed;
    if (leg==0) ++stream->primaryMacFinalFailed; else ++stream->backupMacFinalFailed;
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
double g_failoverRecoveryDwellS=5.0;
double g_failoverNoDeliveryTimeoutS=0.25;
void FailoverEvent(Stream* stream, const char* event)
{
    const double now = Simulator::Now().GetSeconds();
    WriteEvent(stream, event, 0, std::numeric_limits<double>::quiet_NaN(), now,
               std::numeric_limits<double>::quiet_NaN(), stream->txPowerDbm, now, -1, -1, event);
}
void ProvisionServerArp(Stream* stream)
{
    if (!g_prefillServerArp || !stream) return;
    for (auto cache : {stream->arpCache, stream->redundantArpCache}) {
        if (!cache) continue;
        auto entry=cache->Lookup(g_serverIp);
        if (entry && (entry->IsPermanent() || entry->IsAlive() || entry->IsWaitReply())) continue;
        if (!entry) entry=cache->Add(g_serverIp);
        entry->SetMacAddress(g_serverMac);
        entry->MarkPermanent();
        ++stream->arpReprovisions;
    }
}

bool BackupLinkUsable(Stream* stream);
bool BackupLinkRetainableUsable(Stream* stream);
bool EnsureBackupFailoverPower(Stream* stream);

// Send one logical sample through both independently associated radios when the
// opt-in ICU redundant-uplink mode is enabled. Both copies carry the same
// SeqTsHeader, so the server can account for only the first valid arrival.
bool SendCopies(Stream* stream, Ptr<Packet> packet)
{
    if (!stream || !stream->sender || !packet) return false;
    const double now=Simulator::Now().GetSeconds();
    if (stream->failoverUplink && !stream->duplicateUplink && stream->redundantSender &&
        stream->staMac && stream->redundantStaMac && stream->control)
    {
        const bool primaryUp=stream->staMac->IsAssociated();
        const bool backupReady=BackupLinkRetainableUsable(stream);
        bool backupUp=BackupLinkUsable(stream);
        const bool primaryStalled = !stream->primaryOutstanding.empty() &&
            now-stream->primaryOutstanding.begin()->second>=g_failoverNoDeliveryTimeoutS;
        const bool backupStalled = !stream->backupOutstanding.empty() &&
            now-stream->backupOutstanding.begin()->second>=g_failoverNoDeliveryTimeoutS;
        if (!stream->failoverActive && (!primaryUp || primaryStalled) && backupReady) {
            if (!backupUp) backupUp=EnsureBackupFailoverPower(stream);
            if (backupUp) {
                stream->failoverActive=true;
                stream->failoverActivatedAt=now;
                stream->primaryRecoveredSince=-1.;
                ++stream->failoverSwitches;
                FailoverEvent(stream,"failover_active");
            }
        } else if (stream->failoverActive) {
            if (backupReady && !backupUp) backupUp=EnsureBackupFailoverPower(stream);
            if (!backupUp && primaryUp) {
                stream->failoverActive=false;
                stream->primaryRecoveredSince=-1.;
                ++stream->failoverSwitches;
                FailoverEvent(stream,"failback_backup_down");
            } else if (!primaryUp || stream->lastPrimaryDelivery<=stream->failoverActivatedAt ||
                       now-stream->lastPrimaryDelivery>1.0+g_failoverNoDeliveryTimeoutS) {
                stream->primaryRecoveredSince=-1.;
            } else if (stream->primaryRecoveredSince<0.) {
                stream->primaryRecoveredSince=stream->lastPrimaryDelivery;
            } else if (backupStalled || now-stream->primaryRecoveredSince>=g_failoverRecoveryDwellS) {
                stream->failoverActive=false;
                stream->primaryRecoveredSince=-1.;
                ++stream->failoverSwitches;
                FailoverEvent(stream,backupStalled ? "failback_backup_stalled" : "failback_primary_proven");
            }
        }
        if (stream->failoverActive && backupUp) {
            const bool backupOk=DeliverySend(stream, stream->redundantSender, packet->Copy(), 1)>=0;
            if (backupOk) ++stream->failoverPacketsSent;
            // A bounded copy of the same logical sample proves primary recovery.
            // The server deduplicates it; association alone is not liveness proof.
            bool probeOk=false;
            if (primaryUp && now-stream->lastPrimaryProbeAt>=1.0) {
                stream->lastPrimaryProbeAt=now;
                probeOk=DeliverySend(stream, stream->sender, packet->Copy(), 0)>=0;
                if (probeOk) ++stream->primaryProbeSubmitted;
            }
            if (backupOk) return true;
            ++stream->redundantCopySendErrors;
            return probeOk;
        }
    }
    const bool primaryOk = DeliverySend(stream, stream->sender, packet->Copy(), 0) >= 0;
    if (stream->duplicateUplink && stream->redundantSender) {
        if (!BackupLinkUsable(stream)) {
            ++stream->redundantCopiesSkipped;
        } else if (DeliverySend(stream, stream->redundantSender, packet->Copy(), 1) >= 0)
            ++stream->redundantCopiesSubmitted;
        else ++stream->redundantCopySendErrors;
    }
    return primaryOk;
}

void DsRelease(Stream* stream);
void SensorAssoc(Stream* stream, Mac48Address bssid)
{
    ProvisionServerArp(stream);
    ++stream->assocEvents;
    if (stream->everAssociated && stream->associatedBssid != bssid)
    { ++stream->handoverConfirmations; stream->lastHandoverTime=Simulator::Now().GetSeconds(); }
    stream->lastAssociationTime=Simulator::Now().GetSeconds();
    stream->associatedBssid=bssid; stream->hasAssociation=true; stream->everAssociated=true;
    if (stream->dsReleasePending && stream->staMac)
        Simulator::Schedule(Seconds(stream->staMac->m_dsLatency), &DsRelease, stream);
    if (g_icuClass3Recovery && stream->failoverUplink) {
        // Post-association Class 3 AID verification: catches a lost AssocResp ACK
        // without waiting for an application retry and MAC failure timeout.
        Simulator::Schedule(MilliSeconds(5), &CheckClass3Recovery, stream);
        Simulator::Schedule(MilliSeconds(25), &CheckClass3Recovery, stream);
    }
    // Association confirmation ends the pending request. Keeping the old target
    // latched after a later disassociation prevented the controller from
    // retrying that target or selecting a new reachable AP.
    stream->requestedAp=std::numeric_limits<uint32_t>::max();
}
void SensorBackupAssoc(Stream* stream, Mac48Address bssid)
{
    ProvisionServerArp(stream);
    ++stream->backupAssocEvents;
    stream->redundantHasAssociation = true;
    stream->redundantAssociatedBssid = bssid;
    stream->redundantRetargetPending = false;
}
void SensorBackupDeAssoc(Stream* stream, Mac48Address)
{
    ++stream->backupDeassocEvents;
    stream->redundantHasAssociation = false;
}
void CompleteWardRoams(ControlTick* control, uint32_t ward);
void SensorDeAssoc(Stream* stream, Mac48Address)
{
    ++stream->deassocEvents; stream->lastDeassociationTime=Simulator::Now().GetSeconds(); stream->hasAssociation=false;
    // A pending roam that loses its local association (e.g. beacon loss at an
    // unreachable old AP) can no longer send Disassociation; re-evaluate its
    // ward barrier now, as the Disassociation ACK path does, not at the next tick.
    if (stream->disassociationPending && stream->control)
        Simulator::Schedule(NanoSeconds(1), &CompleteWardRoams, stream->control, stream->pendingRoamWard);
}
void SensorBeaconInfo(Stream* stream, StaWifiMac::ApInfo info)
{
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
    double redundantMinRxDbm{-79.};
    uint64_t backupApSafetyOverrides{0};
    uint64_t backupReselections{0};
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
    if (stream->redundantSender) stream->redundantSender->SetIpTos(tos);
    if (stream->redundantStaMac) stream->redundantQueue=stream->redundantStaMac->GetTxopQueue(QosUtilsMapTidToAc(tid));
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
            WriteEvent(stream, "cap_dropped", stream->nextSequence - 1, now,
                       std::numeric_limits<double>::quiet_NaN(),
                       std::numeric_limits<double>::quiet_NaN(), stream->txPowerDbm, now,
                       -1, -1, "admission_cap");
        if (stream->owner && stream->owner->tickEvents.size() < 10000)
        {
            std::ostringstream event; event << std::setprecision(12)
                << "{\"event\":\"cap_dropped\",\"station\":" << stream->station
                << ",\"sequence\":" << (stream->nextSequence-1) << ",\"generation_s\":"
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
        !stream->applicationPending.empty() && MacQueuePackets(stream) == 0)
    {
        // Python attempts queue[-1]: the newest queued sample, not the oldest.
        auto& newest = stream->applicationPending.back();
        ProvisionServerArp(stream);
        if (SendCopies(stream, newest.packet))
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

// Standards-shaped IEEE 802.11 Class 3 mismatch recovery (opt-in --icuClass3Recovery=1):
// When a lost AssocResp/ReassocResp ACK leaves an ICU STA believing it is associated
// while the AP has discarded its AID, trigger bounded recovery immediately on MAC failure
// instead of waiting for the next 250 ms controller poll.
void CheckClass3Recovery(Stream* stream)
{
    if (!g_icuClass3Recovery || !stream || !stream->enabled || !stream->failoverUplink ||
        !stream->staMac || !stream->control || !stream->staMac->IsAssociated()) return;
    const auto actualAp = ActiveApIndex(stream->control, stream);
    if (actualAp == std::numeric_limits<uint32_t>::max() ||
        actualAp >= stream->control->apMacs.size() ||
        !stream->control->apMacs[actualAp]) return;
    const auto staAddr = Mac48Address::ConvertFrom(stream->staMac->GetAddress());
    if (stream->control->apMacs[actualAp]->IsAssociated(staAddr).has_value()) return;
    const double now = Simulator::Now().GetSeconds();
    const double cooldown = std::min(5.0, 0.25 * std::pow(2.0, std::min<uint64_t>(4, stream->class3Consecutive)));
    if (now - stream->lastClass3RecoveryAt < cooldown) return;
    stream->lastClass3RecoveryAt = now;
    ++stream->class3Recoveries;
    ++stream->class3Consecutive;
    FailoverEvent(stream, "class3_recovery");
    stream->staMac->NotifyChannelSwitching(0);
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

void ReleaseApMembership(Ptr<ApWifiMac> ap, Mac48Address address)
{
    if (!ap || address == Mac48Address::GetBroadcast() || address.IsGroup()) return;
    WifiMacHeader header;
    header.SetType(WIFI_MAC_MGT_DISASSOCIATION);
    header.SetAddr1(ap->GetAddress());
    header.SetAddr2(address);
    header.SetAddr3(ap->GetAddress());
    header.SetDsNotFrom();
    header.SetDsNotTo();
    const uint8_t reason[2] = {3, 0};
    auto mpdu = Create<WifiMpdu>(Create<Packet>(reason, sizeof(reason)), header);
    (PeekPointer(ap)->*ApReceiveAccess())(mpdu, 0);
}

int AppliedWardCode(const ControlTick* control, uint32_t ward)
{
    if (const auto it = control->appliedRisCodes.find(ward); it != control->appliedRisCodes.end())
        return it->second;
    if (const auto it = control->wardCodes.find(ward); it != control->wardCodes.end())
        return it->second;
    return -1;
}

// Explicit geometry contract: code >= 0 selects that RIS phase; code -1 is the
// direct/non-RIS path. Legacy single-path fixtures with only code -1 remain
// valid as an explicit single modeled path.
bool PathLossFor(const ControlTick* control, uint32_t station, uint32_t ap, int code, double& loss)
{
    const uint32_t targetNode = static_cast<uint32_t>(control->sensorWards.size()) + ap;
    const LinkKey key{station, targetNode};
    const auto paths = control->linkLosses.find(key);
    if (paths == control->linkLosses.end()) return false;
    auto selected = paths->second.find(code);
    if (selected == paths->second.end())
    {
        selected = paths->second.find(-1);
        if (selected == paths->second.end()) return false;
    }
    loss = selected->second - ShadowDb(control, key);
    return true;
}

double PredictedRxDbm(const ControlTick* control, uint32_t station, uint32_t ap, int code, double powerDbm)
{
    double loss = 0.;
    if (!PathLossFor(control, station, ap, code, loss)) return -std::numeric_limits<double>::infinity();
    return powerDbm - loss;
}

void SetSensorPower(Stream* stream, double dbm);

uint32_t SelectBackupApFor(const ControlTick* control, const Stream* stream, int code,
                           uint32_t primaryAp, bool preferCurrent)
{
    const uint32_t apCount = static_cast<uint32_t>(control->apSsids.size());
    const double capPower = control->powerDbm;
    const auto feasible = [&](uint32_t ap) {
        if (ap >= apCount || ap == primaryAp || ap == stream->designatedPrimaryAp) return false;
        if (ap >= control->apEnabled.size() || !control->apEnabled[ap]) return false;
        const double rx = PredictedRxDbm(control, stream->station, ap, code, capPower);
        return std::isfinite(rx) && rx >= control->redundantMinRxDbm;
    };
    if (preferCurrent && stream->redundantAp < apCount && feasible(stream->redundantAp))
        return stream->redundantAp;
    uint32_t best = std::numeric_limits<uint32_t>::max();
    double bestRx = -std::numeric_limits<double>::infinity();
    for (uint32_t ap = 0; ap < apCount; ++ap)
    {
        if (ap >= control->apEnabled.size() || !control->apEnabled[ap]) continue;
        if (ap == primaryAp || ap == stream->designatedPrimaryAp) continue;
        const double rx = PredictedRxDbm(control, stream->station, ap, code, capPower);
        if (!std::isfinite(rx) || rx < control->redundantMinRxDbm) continue;
        if (rx > bestRx + 1e-12) { bestRx = rx; best = ap; }
    }
    return best;
}

bool BackupLinkFeasibleAtPower(const ControlTick* control, const Stream* stream, uint32_t ap, double powerDbm)
{
    if (!control || !stream || ap >= control->apSsids.size()) return false;
    if (ap >= control->apEnabled.size() || !control->apEnabled[ap]) return false;
    const int code = AppliedWardCode(control, stream->ward);
    const double rx = PredictedRxDbm(control, stream->station, ap, code, powerDbm);
    return std::isfinite(rx) && rx >= control->redundantMinRxDbm;
}

bool BackupLinkFeasible(const ControlTick* control, const Stream* stream, uint32_t ap)
{
    return stream && BackupLinkFeasibleAtPower(control, stream, ap, stream->txPowerDbm);
}

bool BackupLinkRetainable(const ControlTick* control, const Stream* stream, uint32_t ap)
{
    return control && BackupLinkFeasibleAtPower(control, stream, ap, control->powerDbm);
}

bool BackupLinkUsableAtPower(Stream* stream, double powerDbm)
{
    if (!stream || !stream->redundantStaMac || !stream->redundantStaMac->IsAssociated() ||
        !stream->redundantHasAssociation || stream->redundantRetargetPending || !stream->control)
        return false;
    const auto* control=stream->control;
    const uint32_t ap=stream->redundantAp;
    if (ap>=control->apBssids.size() || stream->redundantAssociatedBssid!=control->apBssids[ap] ||
        !BackupLinkFeasibleAtPower(control,stream,ap,powerDbm) || ap>=control->apMacs.size() || !control->apMacs[ap])
        return false;
    return control->apMacs[ap]->IsAssociated(stream->redundantStaMac->GetAddress()).has_value();
}

bool BackupLinkUsable(Stream* stream)
{
    return stream && BackupLinkUsableAtPower(stream, stream->txPowerDbm);
}

bool BackupLinkRetainableUsable(Stream* stream)
{
    return stream && stream->control && BackupLinkUsableAtPower(stream, stream->control->powerDbm);
}

bool EnsureBackupFailoverPower(Stream* stream)
{
    if (!stream || !stream->control) return false;
    const auto* control=stream->control;
    const uint32_t ap=stream->redundantAp;
    if (!BackupLinkUsableAtPower(stream, control->powerDbm)) return false;
    const int code = AppliedWardCode(control, stream->ward);
    double loss = 0.;
    if (!PathLossFor(control, stream->station, ap, code, loss)) return false;
    const double needed = std::clamp(loss + control->redundantMinRxDbm + 3.0,
                                     stream->txPowerDbm, control->powerDbm);
    if (needed > stream->txPowerDbm + 1e-9) SetSensorPower(stream, needed);
    return BackupLinkUsable(stream);
}

uint32_t BackupActiveApIndex(const ControlTick* control, const Stream* stream)
{
    if (!stream || !stream->redundantHasAssociation) return std::numeric_limits<uint32_t>::max();
    const auto found = std::find(control->apBssids.begin(), control->apBssids.end(),
                                 stream->redundantAssociatedBssid);
    return found == control->apBssids.end()
        ? std::numeric_limits<uint32_t>::max()
        : static_cast<uint32_t>(std::distance(control->apBssids.begin(), found));
}

void RetargetBackup(ControlTick* control, Stream* stream, uint32_t newAp)
{
    if (!control || !stream || !stream->redundantStaMac) return;
    const uint32_t oldAp = stream->redundantAp;
    if (newAp == oldAp) return;
    const uint32_t apCount = static_cast<uint32_t>(control->apSsids.size());
    if (stream->redundantHasAssociation && !stream->redundantAssociatedBssid.IsGroup())
    {
        for (uint32_t ap = 0; ap < apCount && ap < control->apMacs.size(); ++ap)
            if (control->apMacs[ap] && control->apBssids[ap] == stream->redundantAssociatedBssid)
            {
                ReleaseApMembership(control->apMacs[ap], stream->redundantStaMac->GetAddress());
                break;
            }
    }
    stream->redundantAp = newAp;
    if (stream->station < control->receiver->redundantApByStation.size())
        control->receiver->redundantApByStation[stream->station] = newAp;
    stream->backupOutstanding.clear();
    stream->redundantHasAssociation = false;
    ++stream->backupReselections;
    ++control->backupReselections;
    std::string detail = "from_ap_" + std::to_string(oldAp) + "_to_ap_" +
        (newAp < apCount ? std::to_string(newAp) : std::string("none"));
    WriteEvent(stream, "backup_reselected", 0, std::numeric_limits<double>::quiet_NaN(),
               Simulator::Now().GetSeconds(), std::numeric_limits<double>::quiet_NaN(),
               stream->txPowerDbm, Simulator::Now().GetSeconds(), 1,
               newAp < apCount ? static_cast<int>(newAp) : -1, detail);
    if (newAp >= apCount)
    {
        stream->redundantRetargetPending = false;
        if (stream->redundantStaMac->IsAssociated()) stream->redundantStaMac->NotifyChannelSwitching(0);
        return;
    }
    // Retarget the live manager. Replacing/disposing it while ns-3 has a
    // scheduled EndScanning callback leaves that callback with a dead MAC.
    auto manager = stream->redundantAssociationManager;
    if (!manager) {
        manager = CreateObject<TargetApAssocManager>();
        stream->redundantAssociationManager = manager;
        stream->redundantStaMac->SetAssocManager(manager);
    }
    manager->SetTargetBssid(control->apBssids.at(newAp));
    stream->redundantRetargetPending = true;
    stream->redundantStaMac->SetAttribute("ActiveProbing", BooleanValue(true));
    stream->redundantStaMac->NotifyChannelSwitching(0);
}

void RevalidateBackups(ControlTick* control)
{
    for (auto* stream : control->streams)
    {
        if (!stream || !stream->redundantStaMac) continue;
        uint32_t primaryAp = ActiveApIndex(control, stream);
        if (primaryAp == std::numeric_limits<uint32_t>::max())
            primaryAp = stream->designatedPrimaryAp;
        const int code = AppliedWardCode(control, stream->ward);
        const uint32_t selected = SelectBackupApFor(control, stream, code, primaryAp, true);
        if (selected != stream->redundantAp)
            RetargetBackup(control, stream, selected);
        else if (stream->redundantAp < control->apSsids.size() && stream->redundantHasAssociation &&
                 !BackupLinkRetainable(control, stream, stream->redundantAp))
        {
            // Keep the association state visible while primary TPC dips; retarget only
            // when a shared RIS/shadow/AP transition makes the path infeasible at max power.
            RetargetBackup(control, stream,
                           SelectBackupApFor(control, stream, code, primaryAp, false));
        }
    }
}

bool WardBackupChanging(const ControlTick* control, uint32_t ward)
{
    for (const auto* stream : control->streams)
        if (stream && stream->ward == ward && stream->redundantRetargetPending) return true;
    return false;
}

bool ApDisableWouldStrandBackup(const ControlTick* control, uint32_t disabledAp)
{
    for (const auto* stream : control->streams)
    {
        if (!stream || !stream->redundantStaMac) continue;
        uint32_t primaryAp = ActiveApIndex(control, stream);
        if (primaryAp == std::numeric_limits<uint32_t>::max())
            primaryAp = stream->designatedPrimaryAp;
        if (primaryAp == disabledAp) continue; // primary is handled by the existing AP-move flow
        const int code = AppliedWardCode(control, stream->ward);
        bool alternate = false;
        for (uint32_t ap = 0; ap < control->apSsids.size(); ++ap)
        {
            if (ap == disabledAp || ap == primaryAp || ap == stream->designatedPrimaryAp) continue;
            if (ap >= control->apEnabled.size() || !control->apEnabled[ap]) continue;
            const double rx = PredictedRxDbm(control, stream->station, ap, code, control->powerDbm);
            if (std::isfinite(rx) && rx >= control->redundantMinRxDbm) { alternate = true; break; }
        }
        if (!alternate) return true;
    }
    return false;
}

void BeginTargetScan(Stream* stream)
{
    if (!stream || !stream->disassociationPending || !stream->staMac ||
        !stream->pendingAssociationManager)
        return;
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
    RevalidateBackups(control);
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
    if (stream->adaptiveThreshold>0. && MacQueuePackets(stream)>0)
    {
        stream->nextSampleTime=AlignAdaptiveSampleTime(stream,
            now+std::min(stream->adaptiveCooldown,stream->samplingQuantum>0.
                ? stream->samplingQuantum : .05));
        stream->nextSend=Simulator::Schedule(Seconds(std::max(1e-6,stream->nextSampleTime-now)),
                                             &Send,socket,stream,bytes);
        return;
    }
    SeqTsHeader header;
    header.SetSeq(stream->nextSequence++);
    ++stream->sent;
    if (stream->eventFile)
    {
        const double now = Simulator::Now().GetSeconds();
        WriteEvent(stream, "generated", header.GetSeq(), now,
                   std::numeric_limits<double>::quiet_NaN(),
                   std::numeric_limits<double>::quiet_NaN(), stream->txPowerDbm, now);
    }
    if (stream->owner && stream->owner->tickEvents.size()<10000)
    {
        std::ostringstream event; event<<std::setprecision(12)
            <<"{\"event\":\"generated\",\"station\":"<<stream->station
            <<",\"sequence\":"<<header.GetSeq()<<",\"generation_s\":"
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
    if (stream->testReplayAfterUnique && stream->sent == 1)
        stream->testReplayPacket = packet->Copy();
    ProvisionServerArp(stream);  // ns-3 clears ARP entries at link-up; restore before sending
    if (stream->serviceEnabled) QueueServiceSample(stream, header, packet, now);
    else if (SendCopies(stream, packet)) ++stream->applicationSubmitted;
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

// A deadline ends application retry eligibility; it never rewrites server AoI.
// A copy already in flight may still arrive and is counted as an expired late arrival.
void ExpireAdaptivePending(Stream* stream, double now)
{
    if (!stream->adaptiveBackpressure || stream->serviceEnabled || stream->pendingLifetimeS<=0.) return;
    while (!stream->applicationPending.empty() && stream->applicationPending.front().expiresAt<=now+1e-9)
    {
        const auto pending=stream->applicationPending.front();
        stream->applicationPending.pop_front();
        ++stream->applicationExpired;
        stream->expiredSequences.insert(pending.sequence);
        if (stream->eventFile)
            WriteEvent(stream, "application_expired", pending.sequence, pending.generation,
                       std::numeric_limits<double>::quiet_NaN(),
                       std::numeric_limits<double>::quiet_NaN(), stream->txPowerDbm, now,
                       -1, -1, "deadline_expiry");
    }
}

void EmitSample(Ptr<Socket> socket, Stream* stream, uint32_t bytes, double now)
{
    SeqTsHeader header;
    header.SetSeq(stream->nextSequence++);
    ++stream->sent;
    if (stream->eventFile)
        WriteEvent(stream, "generated", header.GetSeq(), now,
                   std::numeric_limits<double>::quiet_NaN(),
                   std::numeric_limits<double>::quiet_NaN(), stream->txPowerDbm, now);
    if (stream->owner && stream->owner->tickEvents.size()<10000)
    {
        std::ostringstream event; event<<std::setprecision(12)
            <<"{\"event\":\"generated\",\"station\":"<<stream->station
            <<",\"sequence\":"<<header.GetSeq()<<",\"generation_s\":"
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
    if (stream->testReplayAfterUnique && stream->sent == 1)
        stream->testReplayPacket = packet->Copy();
    if (stream->serviceEnabled)
        QueueServiceSample(stream, header, packet, now);
    else if (stream->adaptiveThreshold > 0. && stream->samplingQuantum > 0.)
        stream->applicationPending.push_back({header.GetSeq(), now, packet->Copy(), false,
            stream->adaptiveBackpressure && stream->pendingLifetimeS>0. ? now+stream->pendingLifetimeS : std::numeric_limits<double>::infinity()});
    if (!stream->serviceEnabled) {
        if (SendCopies(stream, packet)) ++stream->applicationSubmitted;
        else ++stream->applicationSendErrors;
    }
    stream->lastSampleTime=now;
    stream->lastApplicationSend=now;
}

void RetryOldestPending(Ptr<Socket> socket, Stream* stream, uint32_t bytes, double now)
{
    if (stream->applicationPending.empty()) return;
    const auto pending = stream->applicationPending.front();
    auto packet = pending.packet->Copy();
    ProvisionServerArp(stream);
    ++stream->applicationRetryAttempts;
    if (SendCopies(stream, packet)) ++stream->applicationRetrySubmitted;
    else ++stream->applicationSendErrors;
    stream->lastApplicationSend=now;
    if (stream->eventFile)
        WriteEvent(stream, "retry", pending.sequence, pending.generation,
                   std::numeric_limits<double>::quiet_NaN(),
                   std::numeric_limits<double>::quiet_NaN(), stream->txPowerDbm, now,
                   -1, -1, "application_resubmission");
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
    ExpireAdaptivePending(stream, now);
    const bool applicationQueued=stream->adaptiveBackpressure && !stream->applicationPending.empty();
    // Expired MAC copies must not keep the source blocked after application expiry.
    // MAC queue capacity/retry policy still applies to every new submission.
    const bool bounded=stream->adaptiveBackpressure && !stream->serviceEnabled && stream->pendingLifetimeS>0.;
    const bool queued=applicationQueued || (!bounded && MacQueuePackets(stream)>0);
    // Match Python backpressure at the application packet level, not just the
    // transient 802.11 MAC queue. If the radio permanently drops an MPDU, the
    // packet retains its sequence and generation timestamp until valid delivery
    // or its configured application deadline; expiry does not refresh server AoI.
    if (applicationQueued)
    {
        if (MacQueuePackets(stream)==0 &&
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
    stream->primaryTxPowerDbm=dbm;
    stream->backupTxPowerDbm=dbm;
    for (const auto& phy : {stream->phy, stream->redundantPhy})
    {
        if (!phy) continue;
        phy->SetAttribute("TxPowerStart",DoubleValue(dbm));
        phy->SetAttribute("TxPowerEnd",DoubleValue(dbm));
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
    for (auto* stream: control->streams) { ExpireAdaptivePending(stream, now); ProvisionServerArp(stream); }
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
             <<",\"application_expired\":"<<stream->applicationExpired
             <<",\"expired_late_received\":"<<stream->expiredLateReceived
             <<",\"application_retry_attempts\":"<<stream->applicationRetryAttempts
             <<",\"application_retry_submitted\":"<<stream->applicationRetrySubmitted
             <<",\"application_send_errors\":"<<stream->applicationSendErrors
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
                    if(!first) ids<<',';
                    first=false;
                    ids<<peer->station;
                }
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
             <<",\"mac_queue_packets\":"<<MacQueuePackets(stream)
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
    std::map<uint32_t,double> stationPendingLifetimes;
    ParseWardMap(line,"station_pending_lifetimes_s",stationPendingLifetimes);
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
        const double roamRetryAfter = std::max(0.25, control->period);
        const bool unassocRetry = stream->staMac && !stream->staMac->IsAssociated() &&
                                  stream->requestedAp == ap &&
                                  now - stream->handoverRequestTime >= roamRetryAfter;
        const bool retryExpired = unassocRetry || (stream->requestedAp == ap && actual != ap &&
                                  now - stream->handoverRequestTime >= std::max(2.0, 4.0 * control->period));
        if (actual != ap && (stream->requestedAp != ap || retryExpired) &&
            stream->associationManager && stream->staMac)
        {
            if (ap >= control->apEnabled.size() || !control->apEnabled[ap])
            { ++stream->handoverRejections; continue; }
            // Controller actions are refreshed at every epoch. If the station
            // is already scanning for this target, do not restart its scan
            // before beacons/association responses can complete. Let the
            // in-flight request finish; permit retry only after roamRetryAfter.
            if (!stream->staMac->IsAssociated() && stream->requestedAp == ap &&
                now - stream->handoverRequestTime < roamRetryAfter)
                continue;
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
                    if (stream->disassociationPending) { ++stream->handoverRejections; continue; }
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
                // Initial association / already-disassociated recovery: reuse the
                // live association manager when present so a pending EndScanning
                // callback never dereferences a disposed manager.
                if (stream->associationManager) {
                    stream->associationManager->SetTargetBssid(control->apBssids.at(ap));
                } else {
                    stream->staMac->SetAssocManager(targetManager);
                    stream->associationManager = targetManager;
                }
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
            if (ApDisableWouldStrandBackup(control, ap)) continue;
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
        if (const auto lifetime=stationPendingLifetimes.find(stream->station); lifetime!=stationPendingLifetimes.end() && std::isfinite(lifetime->second) && lifetime->second>=0.)
            stream->pendingLifetimeS=lifetime->second; // only future samples; existing expiry is immutable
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
    RevalidateBackups(control);
    Simulator::Schedule(Seconds(control->period),&ControllerTick,control);
}

int main(int argc, char** argv)
{
    std::string input, profile = "pi4", mode = "offline", eventPath;
    double duration = 8., interval = .05, powerDbm = 17., staggerFraction = .9;
    uint32_t seed = 1, bytes = 128, testDropFirst = 0;
    uint32_t testSequenceStart = 0, testReplayAfterUnique = 0;
    double testPrimaryBlackholeStart=-1., testPrimaryBlackholeEnd=-1.;
    bool adaptiveBackpressure = false;
    bool duplicateIcu = false, failoverIcu = false;
    double failoverRecoveryDwellS=5.0;
    double failoverNoDeliveryTimeoutS=0.25;
    double redundantMinRxDbm = -79.0;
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
    cli.AddValue("duplicateIcu", "Opt-in: attach a second STA to a distinct feasible AP and duplicate ICU (TID 6) uplink packets", duplicateIcu);
    cli.AddValue("failoverIcu", "Opt-in: attach a second STA and use it when the primary is down or has stopped delivering", failoverIcu);
    cli.AddValue("redundantMinRxDbm", "Minimum predicted direct-path receive power for a secondary AP (dBm)", redundantMinRxDbm);
    cli.AddValue("failoverRecoveryDwell", "Seconds primary must stay associated before failback from secondary (default 5)", failoverRecoveryDwellS);
    cli.AddValue("failoverNoDeliveryTimeout", "Seconds without primary server delivery before failover (default 0.25)", failoverNoDeliveryTimeoutS);
    cli.AddValue("icuClass3Recovery", "Opt-in: trigger immediate bounded IEEE 802.11 Class 3 recovery when an ICU STA is associated to an AP that has no AID entry for it", g_icuClass3Recovery);
    cli.AddValue("testDropFirst", "Regression only: drop this many first server arrivals per station", testDropFirst);
    cli.AddValue("testSequenceStart", "Regression only: initial wire sequence for station 0", testSequenceStart);
    cli.AddValue("testReplayAfterUnique", "Regression only: replay station 0's first packet on both sockets after this many unique server deliveries", testReplayAfterUnique);
    cli.AddValue("testPrimaryBlackholeStart", "Regression only: traffic-relative start of station 0 primary RF blackhole", testPrimaryBlackholeStart);
    cli.AddValue("testPrimaryBlackholeEnd", "Regression only: traffic-relative end of station 0 primary RF blackhole", testPrimaryBlackholeEnd);
    cli.AddValue("controlFd", "Optional inherited local stream socket for persistent controller ticks", controlFd);
    cli.AddValue("controlInterval", "Controller feedback interval in seconds", controlInterval);
    cli.AddValue("samplingQuantum", "Optional adaptive-sampling decision grid; zero keeps continuous event timing", samplingQuantum);
    cli.AddValue("nakagamiM", "Optional Nakagami-m small-scale fading on every link (0 = off, historical)", nakagamiM);
    cli.Parse(argc, argv);
    if ((profile != "pi4" && profile != "wifi6") || (mode != "offline" && mode != "realtime")
        || duration <= 0 || interval <= 0 || bytes == 0 || seed == 0
        || staggerFraction < 0 || staggerFraction > 1 || controlInterval <= 0 || samplingQuantum < 0
        || (nakagamiM != 0. && nakagamiM < .5) || !std::isfinite(nakagamiM)
        || !std::isfinite(redundantMinRxDbm) || redundantMinRxDbm > 0.
        || (duplicateIcu && failoverIcu) || (testReplayAfterUnique && (!duplicateIcu || testReplayAfterUnique <= 2048))
        || !std::isfinite(failoverRecoveryDwellS)
        || failoverRecoveryDwellS < 1.0 || !std::isfinite(failoverNoDeliveryTimeoutS)
        || failoverNoDeliveryTimeoutS < 0.1
        || ((testPrimaryBlackholeStart>=0. || testPrimaryBlackholeEnd>=0.) &&
            !(testPrimaryBlackholeStart>=0. && testPrimaryBlackholeEnd>testPrimaryBlackholeStart
              && testPrimaryBlackholeEnd<duration)))
    {
        std::cerr << "Invalid validation parameters\n";
        return 2;
    }
    g_failoverRecoveryDwellS=failoverRecoveryDwellS;
    g_failoverNoDeliveryTimeoutS=failoverNoDeliveryTimeoutS;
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
    std::vector<double> sensorPendingLifetimes(stations, 0.);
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
        double pendingLifetime=0.; row >> pendingLifetime; // Optional per-class application deadline; 0 = historical.
        if (!std::isfinite(pendingLifetime) || pendingLifetime<0.) { std::cerr << "Invalid pending lifetime\n"; return 2; }
        if (id<stations) sensorPendingLifetimes[id]=pendingLifetime;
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
    std::vector<uint32_t> redundantAp(stations, std::numeric_limits<uint32_t>::max());
    auto loss = CreateObject<MatrixPropagationLossModel>();
    loss->SetDefaultLoss(200.);
    std::map<LinkKey,std::map<int,double>> linkLosses;
    std::map<LinkKey,uint32_t> linkWards;
    std::map<uint32_t,int> initialWardCodes;
    std::string edgeLine;
    while (std::getline(geometry,edgeLine))
    {
        if (edgeLine.rfind("I ",0)==0) {
            std::istringstream initial(edgeLine.substr(2));
            uint32_t ward; int code;
            if (!(initial>>ward>>code) || code<0) { std::cerr << "Invalid initial RIS code\n"; return 2; }
            initialWardCodes[ward]=code;
            continue;
        }
        std::istringstream row(edgeLine); uint32_t source,target; double third,db; int code=-1;
        if (!(row>>source>>target>>third) || source>=nodes.GetN() || target>=nodes.GetN()) continue;
        if(row>>db) code=static_cast<int>(third); else db=third;
        const LinkKey key{source,target}; linkLosses[key][code]=db;
        if(source<stations && target>=stations && nodeWard[source]>0 && nodeWard[source]==nodeWard[target])
            linkWards[key]=nodeWard[source];
        if(code==-1) loss->SetLoss(nodes.Get(source)->GetObject<MobilityModel>(),
                                   nodes.Get(target)->GetObject<MobilityModel>(),db);
    }
    for (const auto& [key,ward]:linkWards)
        if (const auto initial=initialWardCodes.find(ward); initial!=initialWardCodes.end())
        {
            const auto selected=linkLosses.at(key).find(initial->second);
            if (selected==linkLosses.at(key).end()) { std::cerr << "Missing initial RIS path\n"; return 2; }
            loss->SetLoss(nodes.Get(key.first)->GetObject<MobilityModel>(),
                          nodes.Get(key.second)->GetObject<MobilityModel>(),selected->second);
        }
    if (testPrimaryBlackholeStart>=0.)
    {
        const auto path=linkLosses.find(LinkKey{0,stations+associated[0]});
        if (path==linkLosses.end() || !path->second.contains(-1)) {
            std::cerr << "Primary blackhole fixture needs a direct primary path\n";
            return 2;
        }
        const auto a=nodes.Get(0)->GetObject<MobilityModel>();
        const auto b=nodes.Get(stations+associated[0])->GetObject<MobilityModel>();
        const double normalLoss=path->second.at(-1);
        Simulator::Schedule(Seconds(1.+testPrimaryBlackholeStart),
            [loss,a,b] { loss->SetLoss(a,b,200.); });
        Simulator::Schedule(Seconds(1.+testPrimaryBlackholeEnd),
            [loss,a,b,normalLoss] { loss->SetLoss(a,b,normalLoss); });
    }
    // Select a distinct secondary AP only when its direct path is feasible at the
    // configured sensor power. This avoids choosing an AP based on a different RIS
    // phase than the primary; later phase changes remain one shared ward action.
    if (duplicateIcu || failoverIcu)
    {
        for (uint32_t id=0; id<stations; ++id)
        {
            if (sensorPriorityTids[id] != 6) continue;
            double bestLoss=std::numeric_limits<double>::infinity();
            for (uint32_t ap=0; ap<apCount; ++ap)
            {
                if (ap==associated[id]) continue;
                const auto paths=linkLosses.find(LinkKey{id, stations+ap});
                if (paths==linkLosses.end()) continue;
                const auto code=initialWardCodes.contains(sensorWard[id]) ? initialWardCodes.at(sensorWard[id]) : -1;
                const auto selected=paths->second.find(code);
                if (selected==paths->second.end() || powerDbm-selected->second < redundantMinRxDbm) continue;
                if (selected->second < bestLoss) { bestLoss=selected->second; redundantAp[id]=ap; }
            }
        }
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
        if (!eventFile)
        {
            std::cerr << "Cannot create packet event file\n";
            return 2;
        }
        eventFile << "event,station,sequence,generation_s,server_receive_s,age_s,tx_power_dbm,event_time_s,leg,ap_index,detail\n";
    }
    std::vector<Ipv4Address> stationIp(stations);
    std::vector<Ptr<WifiPhy>> radioPhys;
    std::vector<Ptr<WifiNetDevice>> sensorDevices(stations);
    std::vector<Ptr<WifiNetDevice>> redundantDevices(stations);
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
        apDevice->GetMac()->TraceConnectWithoutContext("MacRx",MakeBoundCallback(&DeliveryAp,ap));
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
    NetDeviceContainer redundantWifiDevices;
    for (uint32_t id=0; id<stations; ++id)
    {
        if (redundantAp[id] >= apCount) continue;
        auto devices=wifi.Install(phy,staMacHelper,NodeContainer(sensors.Get(id)));
        auto device=DynamicCast<WifiNetDevice>(devices.Get(0));
        redundantDevices[id]=device;
        redundantWifiDevices.Add(device);
        const auto mac=Mac48Address::ConvertFrom(device->GetAddress());
        receiver.stationByMac[mac]=id;
        receiver.redundantMacs.insert(mac);
        receiver.redundantApByStation.resize(stations,std::numeric_limits<uint32_t>::max());
        receiver.redundantApByStation[id]=redundantAp[id];
        radioPhys.push_back(device->GetPhy());
        auto manager=device->GetRemoteStationManager();
        manager->TraceConnectWithoutContext("MacTxDataFailed",MakeCallback(&Receiver::DataFailed,&receiver));
        manager->TraceConnectWithoutContext("MacTxFinalDataFailed",MakeCallback(&Receiver::FinalFailure,&receiver));
    }
    NetDeviceContainer serverLanDevice;
    serverLanDevice.Add(wiredDevices.Get(apCount));
    addressing.SetBase("10.41.0.0", "255.255.0.0");
    auto serverInterfaces = addressing.Assign(serverLanDevice);
    const auto serverIp = serverInterfaces.GetAddress(0);
    auto stationInterfaces = addressing.Assign(stationWifiDevices);
    Ipv4InterfaceContainer redundantInterfaces;
    if (redundantWifiDevices.GetN()>0) redundantInterfaces=addressing.Assign(redundantWifiDevices);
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
    std::vector<Ptr<TargetApAssocManager>> backupManagers(stations);
    std::vector<Ipv4Address> redundantIp(stations,Ipv4Address::GetAny());
    uint32_t redundantAddressIndex=0;
    for (uint32_t id = 0; id < stations; ++id)
    {
        stationIp[id] = stationInterfaces.GetAddress(id);
        auto sta = DynamicCast<StaWifiMac>(sensorDevices[id]->GetMac());
        auto targetManager = CreateObject<TargetApAssocManager>();
        targetManager->SetTargetBssid(apBssids.at(associated[id]));
        sta->SetAssocManager(targetManager);
        targetManagers[id] = targetManager;
        if (redundantDevices[id])
        {
            redundantIp[id]=redundantInterfaces.GetAddress(redundantAddressIndex++);
            auto backupSta=DynamicCast<StaWifiMac>(redundantDevices[id]->GetMac());
            auto backupManager=CreateObject<TargetApAssocManager>();
            backupManager->SetTargetBssid(apBssids.at(redundantAp[id]));
            backupSta->SetAttribute("ActiveProbing",BooleanValue(true));
            backupSta->SetAssocManager(backupManager);
            backupManagers[id]=backupManager;
        }
    }
    const auto udp = TypeId::LookupByName("ns3::UdpSocketFactory");
    auto sink = Socket::CreateSocket(server.Get(0), udp);
    sink->Bind(InetSocketAddress(Ipv4Address::GetAny(), 9000));
    sink->SetRecvCallback(MakeCallback(&Receiver::Receive, &receiver));
    for (uint32_t id = 0; id < stations; ++id)
    {
        auto sender = Socket::CreateSocket(sensors.Get(id), udp);
        Ptr<Socket> redundantSender;
        // Both radios share a subnet. Link-down/up can reorder connected routes;
        // a source-IP bind alone does not pin egress to the primary radio.
        sender->BindToNetDevice(sensorDevices[id]);
        // ns-3.44 UDP concrete-address Send bypasses device-filtered RouteOutput.
        // Wildcard local bind keeps the device constraint and chooses its real IP.
        sender->Bind(InetSocketAddress(Ipv4Address::GetAny(), 0));
        sender->Connect(InetSocketAddress(serverIp, 9000));
        if (redundantDevices[id])
        {
            redundantSender=Socket::CreateSocket(sensors.Get(id),udp);
            redundantSender->BindToNetDevice(redundantDevices[id]);
            redundantSender->Bind(InetSocketAddress(Ipv4Address::GetAny(),0));
            redundantSender->Connect(InetSocketAddress(serverIp,9000));
        }
        auto& stream = receiver.streams[stationIp[id].Get()];
        stream.station = id;
        stream.ward = sensorWard[id];
        stream.owner = controlFd >= 0 ? &receiver : nullptr;
        stream.eventFile = eventPath.empty() ? nullptr : &eventFile;
        stream.sender = sender;
        stream.redundantSender=redundantSender;
        stream.duplicateUplink=duplicateIcu && static_cast<bool>(redundantSender);
        stream.failoverUplink=failoverIcu;
        stream.redundantAp=redundantAp[id];
        stream.designatedPrimaryAp=associated[id];
        stream.redundantAssociationManager=backupManagers[id];
        if (redundantDevices[id]) {
            stream.redundantStaMac=DynamicCast<StaWifiMac>(redundantDevices[id]->GetMac());
            stream.redundantPhy=redundantDevices[id]->GetPhy();
            stream.redundantPhy->GetState()->TraceConnectWithoutContext("State",MakeBoundCallback(&SensorPhyState,&stream,1));
            stream.redundantStaMac->TraceConnectWithoutContext("Assoc",MakeBoundCallback(&SensorBackupAssoc,&stream));
            stream.redundantStaMac->TraceConnectWithoutContext("DeAssoc",MakeBoundCallback(&SensorBackupDeAssoc,&stream));
        }
        stream.priorityTid = static_cast<uint8_t>(sensorPriorityTids[id]);
        SetSchedulingTid(&stream, stream.priorityTid);
        stream.interval = sensorIntervals[id];
        stream.samplingQuantum = samplingQuantum;
        stream.adaptiveThreshold = sensorThresholds[id];
        stream.adaptiveCooldown = sensorCooldowns[id];
        stream.adaptiveBackpressure = adaptiveBackpressure;
        stream.pendingLifetimeS = sensorPendingLifetimes[id];
        stream.testDropRemaining = testDropFirst;
        if (id == 0) { stream.nextSequence = testSequenceStart; stream.testReplayAfterUnique = testReplayAfterUnique; }
        stream.txPowerDbm = powerDbm;
        stream.generationStop = 1. + duration;
        stream.enabled = sensorEnabled[id] != 0;
        stream.nominalPowerW = std::pow(10., (powerDbm - 30.) / 10.);
        if (auto device = sensorDevices[id])
        {
            Stream* bound = &stream;
            device->GetMac()->TraceConnectWithoutContext("MacTx",MakeBoundCallback(&DeliveryMac,bound,0,"mac_enqueue"));
            device->GetMac()->TraceConnectWithoutContext("MacTxDrop",MakeBoundCallback(&DeliveryMac,bound,0,"mac_drop"));
            sensors.Get(id)->GetObject<Ipv4L3Protocol>()->TraceConnectWithoutContext("Tx",MakeBoundCallback(&DeliveryIp,bound));
            stream.phy = device->GetPhy();
            stream.phy->GetState()->TraceConnectWithoutContext("State", MakeBoundCallback(&SensorPhyState, bound, 0));
            stream.phy->TraceConnectWithoutContext("PhyTxPsduBegin", MakeBoundCallback(&SensorPsduTx, bound, 0));
            auto manager = device->GetRemoteStationManager();
            manager->TraceConnectWithoutContext("MacTxDataFailed", MakeBoundCallback(&SensorMacFailed, bound, 0));
            manager->TraceConnectWithoutContext("MacTxFinalDataFailed", MakeBoundCallback(&SensorMacFinalFailed, bound, 0));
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
        if (redundantSender)
        {
            receiver.aliases[redundantIp[id].Get()]=&stream;
            auto ipv4=sensors.Get(id)->GetObject<Ipv4L3Protocol>();
            const int32_t iface=ipv4->GetInterfaceForDevice(redundantDevices[id]);
            if (iface>=0) stream.redundantArpCache=ipv4->GetInterface(static_cast<uint32_t>(iface))->GetArpCache();
            auto device=redundantDevices[id];
            device->GetMac()->TraceConnectWithoutContext("MacTx",MakeBoundCallback(&DeliveryMac,&stream,1,"mac_enqueue"));
            device->GetMac()->TraceConnectWithoutContext("MacTxDrop",MakeBoundCallback(&DeliveryMac,&stream,1,"mac_drop"));
            device->GetPhy()->TraceConnectWithoutContext("PhyTxPsduBegin",MakeBoundCallback(&SensorPsduTx,&stream,1));
            device->GetRemoteStationManager()->TraceConnectWithoutContext("MacTxDataFailed",MakeBoundCallback(&SensorMacFailed,&stream,1));
            device->GetRemoteStationManager()->TraceConnectWithoutContext("MacTxFinalDataFailed",MakeBoundCallback(&SensorMacFinalFailed,&stream,1));
            stream.redundantQueue=device->GetMac()->GetTxopQueue(QosUtilsMapTidToAc(stream.priorityTid));
            if (stream.redundantQueue) {
                stream.redundantQueue->TraceConnectWithoutContext("Expired",MakeBoundCallback(&SensorQueueExpired,&stream));
                stream.redundantQueue->TraceConnectWithoutContext("Drop",MakeBoundCallback(&SensorQueueDropped,&stream));
            }
        }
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
    control.appliedRisCodes=initialWardCodes;
    control.redundantMinRxDbm=redundantMinRxDbm;
    for(uint32_t id=0;id<nodes.GetN();++id)control.nodes.push_back(nodes.Get(id));
    control.sensorWards=sensorWard;
    control.apSsids=apSsids; control.apBssids=apBssids;
    receiver.apBssidsForMonitor=apBssids;
    control.apPhys=apPhys; control.apMacs=apMacs; control.apEnabled.assign(apCount,true);
    for (auto& [address, stream]: receiver.streams)
    { control.streams.push_back(&stream); stream.control=&control; }
    if (controlFd >= 0)
        Simulator::Schedule(Seconds(1. + controlInterval),&ControllerTick,&control);
    const double stop = 1. + duration + .25;
    Simulator::Stop(Seconds(stop));
    Simulator::Run();
    for (auto* stream : control.streams) ExpireAdaptivePending(stream, stop);
    uint64_t sent = 0, received = 0, duplicatePackets=0, redundantCopies=0, failoverPackets=0, failoverSwitches=0;
    double ageIntegral = 0., delay = 0.;
    for (const auto& [address, stream] : receiver.streams)
    {
        sent += stream.sent;
        received += stream.received;
        duplicatePackets += stream.duplicatePackets;
        redundantCopies += stream.redundantCopiesSubmitted;
        failoverPackets += stream.failoverPacketsSent;
        failoverSwitches += stream.failoverSwitches;
        delay += stream.delaySum;
        const double elapsed = stop - stream.lastEvent;
        ageIntegral += stream.integral + elapsed * (stream.lastEvent - stream.lastGeneration + elapsed / 2);
    }
    std::cout << std::setprecision(10)
              << "{\"ns3_version\":\"3.44\",\"profile\":\"" << profile
              << "\",\"server_arp_prefilled\":" << (prefillServerArp ? "true" : "false")
              << ",\"stations\":" << stations << ",\"aps\":" << apCount
              << ",\"redundant_radios\":" << redundantWifiDevices.GetN()
              << ",\"redundant_copies_submitted\":" << redundantCopies
              << ",\"failover_packets_submitted\":" << failoverPackets
              << ",\"failover_switches\":" << failoverSwitches
              << ",\"duplicate_packets_suppressed\":" << duplicatePackets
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
                  << ",\"duplicate_packets_suppressed\":" << st->duplicatePackets
                  << ",\"duplicate_stale_packets\":" << st->duplicateStalePackets
                  << ",\"test_replay_primary_sent\":" << st->testReplayPrimarySent
                  << ",\"test_replay_backup_sent\":" << st->testReplayBackupSent
                  << ",\"redundant_copies_submitted\":" << st->redundantCopiesSubmitted
                  << ",\"failover_packets_submitted\":" << st->failoverPacketsSent
                  << ",\"failover_switches\":" << st->failoverSwitches
                  << ",\"failover_active_at_end\":" << (st->failoverActive ? "true" : "false")
                  << ",\"primary_associated_at_end\":" << (st->staMac && st->staMac->IsAssociated() ? "true" : "false")
                  << ",\"backup_associated_at_end\":" << (st->redundantStaMac && st->redundantStaMac->IsAssociated() ? "true" : "false")
                  << ",\"primary_receipts\":" << st->primaryReceipts
                  << ",\"backup_receipts\":" << st->backupReceipts
                  << ",\"primary_probe_submitted\":" << st->primaryProbeSubmitted
                  << ",\"primary_send_errors\":" << st->primarySendErrors
                  << ",\"backup_send_errors\":" << st->backupSendErrors
                  << ",\"primary_mac_failed\":" << st->primaryMacFailed
                  << ",\"backup_mac_failed\":" << st->backupMacFailed
                  << ",\"primary_mac_final_failed\":" << st->primaryMacFinalFailed
                  << ",\"backup_mac_final_failed\":" << st->backupMacFinalFailed
                  << ",\"primary_data_mpdu_tx\":" << st->primaryDataMpduTx
                  << ",\"backup_data_mpdu_tx\":" << st->backupDataMpduTx
                  << ",\"primary_data_mpdu_retries\":" << st->primaryDataMpduRetries
                  << ",\"backup_data_mpdu_retries\":" << st->backupDataMpduRetries
                  << ",\"primary_tx_power_ratio_sum\":" << st->primaryTxPowerRatioSum
                  << ",\"backup_tx_power_ratio_sum\":" << st->backupTxPowerRatioSum
                  << ",\"primary_phy_tx_power_dbm\":" << (st->phy ? st->phy->GetTxPowerStart() : 0.)
                  << ",\"backup_phy_tx_power_dbm\":";
        if (st->redundantPhy) std::cout << st->redundantPhy->GetTxPowerStart(); else std::cout << "null";
        std::cout << ",\"primary_phy_state_s\":";
        if (st->phy) st->primaryPhyState.writeJson(std::cout, stop, st->phy->GetState()->GetState());
        else std::cout << "null";
        std::cout << ",\"backup_phy_state_s\":";
        if (st->redundantPhy) st->backupPhyState.writeJson(std::cout, stop, st->redundantPhy->GetState()->GetState());
        else std::cout << "null";
        std::cout << ",\"backup_reselections\":" << st->backupReselections
                  << ",\"backup_assoc_events\":" << st->backupAssocEvents
                  << ",\"redundant_copy_send_errors\":" << st->redundantCopySendErrors
                  << ",\"redundant_ap_index\":";
        if (st->redundantAp < apCount) std::cout << st->redundantAp; else std::cout << "null";
        std::cout << ",\"application_expired\":" << st->applicationExpired
                  << ",\"expired_late_received\":" << st->expiredLateReceived
                  << ",\"application_retry_attempts\":" << st->applicationRetryAttempts
                  << ",\"application_retry_submitted\":" << st->applicationRetrySubmitted
                  << ",\"application_send_errors\":" << st->applicationSendErrors;
        std::cout << ",\"application_pending_packets\":" << st->applicationPending.size()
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
