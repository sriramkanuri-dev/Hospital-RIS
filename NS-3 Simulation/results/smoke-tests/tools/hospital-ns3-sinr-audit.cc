// AUDIT COPY of src/cpp/hospital-ns3.cc with SINR sample classification. Not the project executable.
#include "ns3/applications-module.h"
#include "ns3/core-module.h"
#include "ns3/csma-module.h"
#include "ns3/internet-module.h"
#include "ns3/mobility-module.h"
#include "ns3/propagation-module.h"
#include "ns3/wifi-module.h"

#include <fstream>
#include <iomanip>
#include <cmath>
#include <iostream>
#include <fstream>
#include <map>
#include <sstream>
#include <limits>
#include <set>
#include <algorithm>
#include <vector>

using namespace ns3;

struct Stream
{
    uint32_t sent{0}, received{0};
    uint32_t station{0};
    double lastGeneration{1.}, lastEvent{1.}, integral{0.}, delaySum{0.};
    std::set<uint32_t> sequences;
    std::ofstream* eventFile{nullptr};
};

struct Receiver
{
    std::map<uint32_t, Stream> streams;
    uint64_t failedAttempts{0}, finalFailures{0};
    double sinrLinearSum{0.}; uint64_t sinrSamples{0};
    void DataFailed(Mac48Address) { ++failedAttempts; }
    void FinalFailure(Mac48Address) { ++finalFailures; }
    // AUDIT INSTRUMENTATION: classify each sample used by the aggregate SINR mean.
    std::map<std::string, uint64_t> kindCount; std::map<std::string, double> kindLinear, kindDb;
    std::vector<double> dataDb; std::map<std::string, std::vector<double>> perSourceDb; uint64_t dataRetry{0};
    void MonitorRx(Ptr<const Packet> packet, uint16_t, WifiTxVector, MpduInfo,
                   SignalNoiseDbm signalNoise, uint16_t)
    {
        const double db = signalNoise.signal - signalNoise.noise;
        const double ratio = std::pow(10., db / 10.);
        if (std::isfinite(ratio) && ratio >= 0.) { sinrLinearSum += ratio; ++sinrSamples; }
        WifiMacHeader hdr; std::string kind = "other";
        if (packet->PeekHeader(hdr))
        {
            if (hdr.IsBeacon()) kind = "beacon";
            else if (hdr.IsData() || hdr.IsQosData()) kind = "data";
            else if (hdr.IsMgt()) kind = "management";
            else if (hdr.IsCtl()) kind = "control";
            if (kind == "data")
            {
                dataDb.push_back(db); if (hdr.IsRetry()) ++dataRetry;
                std::ostringstream key; key << hdr.GetAddr2(); perSourceDb[key.str()].push_back(db);
            }
        }
        ++kindCount[kind]; kindLinear[kind] += ratio; kindDb[kind] += db;
    }

    void Receive(Ptr<Socket> socket)
    {
        Address from;
        while (auto packet = socket->RecvFrom(from))
        {
            const auto source = InetSocketAddress::ConvertFrom(from).GetIpv4().Get();
            auto& stream = streams.at(source);
            SeqTsHeader header;
            packet->RemoveHeader(header);
            if (!stream.sequences.insert(header.GetSeq()).second)
            {
                continue;
            }
            const double now = Simulator::Now().GetSeconds();
            const double elapsed = now - stream.lastEvent;
            const double generation = header.GetTs().GetSeconds();
            if (stream.eventFile)
            {
                *stream.eventFile << "received," << stream.station << ',' << header.GetSeq() << ','
                                  << std::setprecision(12) << generation << ',' << now << ','
                                  << (now - generation) << '\n';
            }
            stream.integral += elapsed * (stream.lastEvent - stream.lastGeneration + elapsed / 2);
            stream.lastEvent = now;
            stream.lastGeneration = std::max(stream.lastGeneration, generation);
            stream.delaySum += now - generation;
            ++stream.received;
        }
    }
};

void Send(Ptr<Socket> socket, Stream* stream, uint32_t bytes)
{
    SeqTsHeader header;
    header.SetSeq(stream->sent++);
    if (stream->eventFile)
    {
        const double now = Simulator::Now().GetSeconds();
        *stream->eventFile << "generated," << stream->station << ',' << header.GetSeq() << ','
                           << std::setprecision(12) << now << ",,\n";
    }
    auto packet = Create<Packet>(bytes);
    packet->AddHeader(header);
    socket->Send(packet);
}

int main(int argc, char** argv)
{
    std::string input, profile = "pi4", mode = "offline", eventPath;
    double duration = 8., interval = .05, powerDbm = 17., staggerFraction = .9;
    uint32_t seed = 1, bytes = 128;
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
    cli.Parse(argc, argv);
    if ((profile != "pi4" && profile != "wifi6") || (mode != "offline" && mode != "realtime")
        || duration <= 0 || interval <= 0 || bytes == 0 || seed == 0
        || staggerFraction < 0 || staggerFraction > 1)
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
    std::vector<uint32_t> associated(stations), sensorEnabled(stations, 1);
    std::vector<double> sensorIntervals(stations, interval);
    geometry.ignore(std::numeric_limits<std::streamsize>::max(), '\n');
    for (uint32_t id = 0; id < nodes.GetN(); ++id)
    {
        std::string line;
        if (!std::getline(geometry, line)) { std::cerr << "Missing node geometry\n"; return 2; }
        std::istringstream row(line);
        Vector position; uint32_t ap = 0; uint32_t enabled = 1; double sampleInterval = interval;
        if (!(row >> position.x >> position.y >> position.z >> ap) || ap >= apCount)
        { std::cerr << "Invalid node geometry\n"; return 2; }
        row >> enabled; // Optional fifth field gates sensors whose modeled battery is depleted.
        row >> sampleInterval; // Optional sixth field applies ward-specific adaptive sampling.
        nodes.Get(id)->GetObject<MobilityModel>()->SetPosition(position);
        if (id < stations)
        { associated[id] = ap; sensorEnabled[id] = enabled ? 1 : 0;
          if (sampleInterval > 0.) sensorIntervals[id] = sampleInterval; }
    }
    auto loss = CreateObject<MatrixPropagationLossModel>();
    loss->SetDefaultLoss(200.);
    uint32_t source, target;
    double db;
    while (geometry >> source >> target >> db)
    {
        loss->SetLoss(nodes.Get(source)->GetObject<MobilityModel>(),
                      nodes.Get(target)->GetObject<MobilityModel>(), db);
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
    addressing.SetBase("10.0.0.0", "255.255.255.0");
    auto wiredAddresses = addressing.Assign(wiredDevices);
    auto serverIp = wiredAddresses.GetAddress(apCount);
    Receiver receiver;
    std::ofstream eventFile;
    if (!eventPath.empty())
    {
        eventFile.open(eventPath);
        if (!eventFile)
        {
            std::cerr << "Cannot create packet event file\n";
            return 2;
        }
        eventFile << "event,station,sequence,generation_s,server_receive_s,age_s\n";
    }
    std::vector<Ipv4Address> stationIp(stations);
    Ipv4StaticRoutingHelper staticRoutes;
    auto serverRoute = staticRoutes.GetStaticRouting(server.Get(0)->GetObject<Ipv4>());
    auto serverDevice = server.Get(0)->GetObject<Ipv4>()->GetInterfaceForDevice(wiredDevices.Get(apCount));
    for (uint32_t ap = 0; ap < apCount; ++ap)
    {
        const Ssid ssid("ward-ap-" + std::to_string(ap));
        WifiMacHelper mac;
        mac.SetType("ns3::ApWifiMac", "Ssid", SsidValue(ssid));
        auto devices = wifi.Install(phy, mac, NodeContainer(aps.Get(ap)));
        auto apDevice = DynamicCast<WifiNetDevice>(devices.Get(0));
        if (apDevice && apDevice->GetPhy())
        {
            apDevice->GetPhy()->TraceConnectWithoutContext("MonitorSnifferRx",
                MakeCallback(&Receiver::MonitorRx, &receiver));
        }
        mac.SetType("ns3::StaWifiMac", "Ssid", SsidValue(ssid), "ActiveProbing", BooleanValue(false));
        std::vector<uint32_t> group;
        for (uint32_t id = 0; id < stations; ++id)
        {
            if (associated[id] == ap)
            {
                group.push_back(id);
                const auto device = wifi.Install(phy, mac, NodeContainer(sensors.Get(id)));
                auto manager = DynamicCast<WifiNetDevice>(device.Get(0))->GetRemoteStationManager();
                manager->TraceConnectWithoutContext("MacTxDataFailed", MakeCallback(&Receiver::DataFailed, &receiver));
                manager->TraceConnectWithoutContext("MacTxFinalDataFailed", MakeCallback(&Receiver::FinalFailure, &receiver));
                devices.Add(device);
            }
        }
        const std::string subnet = "10.1." + std::to_string(ap) + ".0";
        addressing.SetBase(subnet.c_str(), "255.255.255.0");
        auto interfaces = addressing.Assign(devices);
        serverRoute->AddNetworkRouteTo(Ipv4Address(subnet.c_str()), Ipv4Mask("255.255.255.0"),
                                       wiredAddresses.GetAddress(ap), serverDevice);
        for (uint32_t index = 0; index < group.size(); ++index)
        {
            stationIp[group[index]] = interfaces.GetAddress(index + 1);
            auto ipv4 = sensors.Get(group[index])->GetObject<Ipv4>();
            const auto interface = ipv4->GetInterfaceForDevice(devices.Get(index + 1));
            staticRoutes.GetStaticRouting(ipv4)->SetDefaultRoute(interfaces.GetAddress(0), interface);
        }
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
        stream.eventFile = eventPath.empty() ? nullptr : &eventFile;
        if (sensorEnabled[id])
        {
            const double stationInterval = sensorIntervals[id];
            for (double time = staggerFraction * stationInterval * id / stations; time < duration; time += stationInterval)
            {
                Simulator::Schedule(Seconds(1. + time), &Send, sender, &stream, bytes);
            }
        }
    }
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
              << "\",\"stations\":" << stations << ",\"aps\":" << apCount
              << ",\"generated\":" << sent << ",\"received\":" << received
              << ",\"pdr\":" << static_cast<double>(received) / std::max<uint64_t>(sent, 1)
              << ",\"goodput_bps\":" << static_cast<double>(received) * bytes * 8 / (stop - 1.)
              << ",\"mean_aoi_s\":" << ageIntegral / (stations * (stop - 1.))
              << ",\"mean_delay_s\":";
    if (received) std::cout << delay / received;
    else std::cout << "null";
    std::cout << ",\"mac_failed_data_attempts\":" << receiver.failedAttempts
              << ",\"mac_final_data_failures\":" << receiver.finalFailures
              << ",\"mean_rx_sinr_linear\":";
    if (receiver.sinrSamples) std::cout << receiver.sinrLinearSum / receiver.sinrSamples;
    else std::cout << "null";
    std::cout << ",\"rx_sinr_samples\":" << receiver.sinrSamples;
    std::cout << ",\"audit_sinr\":{\"by_kind\":{";
    bool first = true;
    for (const auto& [kind, count] : receiver.kindCount)
    {
        std::cout << (first ? "" : ",") << '"' << kind << "\":{\"samples\":" << count
                  << ",\"mean_linear\":" << receiver.kindLinear[kind] / count
                  << ",\"mean_db\":" << receiver.kindDb[kind] / count << '}';
        first = false;
    }
    auto pct = [](std::vector<double> v, double q) { if (v.empty()) return std::nan("");
        std::sort(v.begin(), v.end()); return v[static_cast<size_t>(q * (v.size() - 1))]; };
    std::vector<double> sourceMeans;
    for (const auto& [key, values] : receiver.perSourceDb)
    { double s = 0; for (double x : values) s += x; sourceMeans.push_back(s / values.size()); }
    std::cout << "},\"data_db_p05\":" << pct(receiver.dataDb, .05) << ",\"data_db_p50\":" << pct(receiver.dataDb, .5)
              << ",\"data_db_p95\":" << pct(receiver.dataDb, .95) << ",\"data_retry_frames\":" << receiver.dataRetry
              << ",\"data_sources\":" << sourceMeans.size()
              << ",\"source_mean_db_min\":" << pct(sourceMeans, 0.) << ",\"source_mean_db_p50\":" << pct(sourceMeans, .5)
              << ",\"source_mean_db_max\":" << pct(sourceMeans, 1.) << "}}\n";
    Simulator::Destroy();
}
