// Selected-scenario packet validation for ns-3.44.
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
#include <regex>
#include <sys/socket.h>
#include <unistd.h>

using namespace ns3;

struct Receiver;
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
    double txPowerDbm{17.};
    double generationStop{std::numeric_limits<double>::infinity()};
    uint32_t ward{0};
    EventId nextSend;
    Receiver* owner{nullptr};
};

struct Receiver
{
    std::map<uint32_t, Stream> streams;
    std::map<Mac48Address, uint32_t> stationByMac;
    std::vector<uint32_t> associatedAp;
    std::vector<double> stationSinrSum;
    std::vector<uint64_t> stationSinrSamples;
    uint64_t failedAttempts{0}, finalFailures{0};
    double sinrLinearSum{0.}; uint64_t sinrSamples{0};
    std::vector<std::string> tickEvents;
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
            if (!stream.sequences.insert(header.GetSeq()).second)
            {
                continue;
            }
            if (stream.sequences.size() > 2048) stream.sequences.erase(stream.sequences.begin());
            const double now = Simulator::Now().GetSeconds();
            const double elapsed = now - stream.lastEvent;
            const double generation = header.GetTs().GetSeconds();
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
    const double ratio = std::pow(10., (signalNoise.signal - signalNoise.noise) / 10.);
    if (std::isfinite(ratio) && ratio >= 0.)
    {
        receiver->sinrLinearSum += ratio; ++receiver->sinrSamples;
        receiver->stationSinrSum[source->second] += ratio;
        ++receiver->stationSinrSamples[source->second];
    }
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
    uint64_t priorSent{0}, priorReceived{0};
    std::map<uint32_t,double> wardIntervals;
    std::map<uint32_t,int> wardCodes;
};

void ApplyRis(ControlTick* control, uint32_t ward, int code)
{
    for (const auto& [key, alternatives]:control->linkLosses)
    {
        const auto edgeWard=control->linkWards.find(key);
        if (edgeWard==control->linkWards.end() || edgeWard->second!=ward) continue;
        auto selected=alternatives.find(code);
        if (selected==alternatives.end()) continue;
        control->propagation->SetLoss(
            control->nodes.at(key.first)->GetObject<MobilityModel>(),
            control->nodes.at(key.second)->GetObject<MobilityModel>(),selected->second);
    }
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

void Send(Ptr<Socket> socket, Stream* stream, uint32_t bytes)
{
    if (Simulator::Now().GetSeconds() >= stream->generationStop) return;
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
    auto packet = Create<Packet>(bytes);
    packet->AddHeader(header);
    socket->Send(packet);
    stream->nextSend = Simulator::Schedule(Seconds(stream->interval), &Send, socket, stream, bytes);
}

void ControllerTick(ControlTick* control)
{
    if (control->fd < 0) return;
    uint64_t sent=0, received=0; double ageSum=0., peakAge=0.;
    const double now=Simulator::Now().GetSeconds();
    for (const auto* stream: control->streams)
    {
        sent += stream->sent; received += stream->received;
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
          << ",\"mean_rx_sinr_linear\":"
          << (control->receiver->sinrSamples ? control->receiver->sinrLinearSum/control->receiver->sinrSamples : 0.)
          << ",\"per_station\":[";
    for(size_t i=0;i<control->streams.size();++i)
    {
        const auto* stream=control->streams[i]; if(i)state<<',';
        state<<"{\"station\":"<<stream->station<<",\"ward\":"<<stream->ward
             <<",\"generated\":"<<stream->sent<<",\"received\":"<<stream->received
             <<",\"age_s\":"<<std::max(0.,now-stream->lastGeneration)
             <<",\"sinr_samples\":"<<control->receiver->stationSinrSamples[stream->station]
             <<",\"sinr_mean_linear\":";
        const auto count=control->receiver->stationSinrSamples[stream->station];
        state<<(count?control->receiver->stationSinrSum[stream->station]/count:0.)<<'}';
    }
    state<<"],\"events\":[";
    for(size_t i=0;i<control->receiver->tickEvents.size();++i)
    { if(i)state<<','; state<<control->receiver->tickEvents[i]; }
    state<<"]}\n";
    control->receiver->tickEvents.clear();
    const auto text=state.str();
    size_t sentBytes=0;
    while(sentBytes<text.size())
    {
        const auto n=send(control->fd,text.data()+sentBytes,text.size()-sentBytes,MSG_NOSIGNAL);
        if(n<=0){control->fd=-1;return;}
        sentBytes+=static_cast<size_t>(n);
    }
    control->priorSent=sent; control->priorReceived=received;
    std::string line; char ch=0;
    while (true)
    {
        const auto n=recv(control->fd,&ch,1,0);
        if (n<=0) { control->fd=-1; return; }
        if (ch=='\n') break;
        if (line.size()<4096) line.push_back(ch);
    }
    std::smatch match;
    if (std::regex_search(line,match,std::regex("\\\"interval_s\\\"\\s*:\\s*([0-9]+(?:\\.[0-9]+)?)")))
        control->interval=std::clamp(std::stod(match[1]),0.05,2.0);
    if (std::regex_search(line,match,std::regex("\\\"tx_power_dbm\\\"\\s*:\\s*([-+]?[0-9]+(?:\\.[0-9]+)?)")))
        control->powerDbm=std::clamp(std::stod(match[1]),0.0,20.0);
    ParseWardMap(line,"sampling_intervals_s",control->wardIntervals);
    ParseWardCodes(line,"ris_codes",control->wardCodes);
    for (auto* stream: control->streams)
    {
        const double nextInterval=control->wardIntervals.count(stream->ward)?
            std::clamp(control->wardIntervals[stream->ward],.05,2.):control->interval;
        const bool cadenceChanged=std::abs(stream->interval-nextInterval)>1e-9;
        stream->interval=nextInterval;
        stream->txPowerDbm=control->powerDbm;
        if (cadenceChanged)
        {
            stream->nextSend.Cancel();
            const double phase=control->staggerFraction*stream->interval*
                stream->station/std::max<size_t>(control->streams.size(),1);
            stream->nextSend=Simulator::Schedule(Seconds(stream->interval+phase),&Send,
                                                  stream->sender,stream,control->bytes);
        }
    }
    for (auto phy: control->phys)
    {
        phy->SetAttribute("TxPowerStart",DoubleValue(control->powerDbm));
        phy->SetAttribute("TxPowerEnd",DoubleValue(control->powerDbm));
    }
    for(const auto& [ward,code]:control->wardCodes) ApplyRis(control,ward,code);
    Simulator::Schedule(Seconds(control->period),&ControllerTick,control);
}

int main(int argc, char** argv)
{
    std::string input, profile = "pi4", mode = "offline", eventPath;
    double duration = 8., interval = .05, powerDbm = 17., staggerFraction = .9;
    uint32_t seed = 1, bytes = 128;
    int controlFd = -1;
    double controlInterval = 1.;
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
    cli.AddValue("controlFd", "Optional inherited local stream socket for persistent controller ticks", controlFd);
    cli.AddValue("controlInterval", "Controller feedback interval in seconds", controlInterval);
    cli.Parse(argc, argv);
    if ((profile != "pi4" && profile != "wifi6") || (mode != "offline" && mode != "realtime")
        || duration <= 0 || interval <= 0 || bytes == 0 || seed == 0
        || staggerFraction < 0 || staggerFraction > 1 || controlInterval <= 0)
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
    geometry.ignore(std::numeric_limits<std::streamsize>::max(), '\n');
    for (uint32_t id = 0; id < nodes.GetN(); ++id)
    {
        std::string line;
        if (!std::getline(geometry, line)) { std::cerr << "Missing node geometry\n"; return 2; }
        std::istringstream row(line);
        Vector position; uint32_t ap = 0; uint32_t enabled = 1; double sampleInterval = interval; uint32_t ward=0;
        if (!(row >> position.x >> position.y >> position.z >> ap) || ap >= apCount)
        { std::cerr << "Invalid node geometry\n"; return 2; }
        row >> enabled; // Optional fifth field gates sensors whose modeled battery is depleted.
        row >> sampleInterval; // Optional sixth field applies ward-specific adaptive sampling.
        row >> ward; // Optional ward identifier enables a single shared ward RIS action.
        nodes.Get(id)->GetObject<MobilityModel>()->SetPosition(position);
        nodeWard[id]=ward;
        if (id < stations)
        {
            associated[id] = ap; sensorEnabled[id] = enabled ? 1 : 0;
            if (sampleInterval > 0.) sensorIntervals[id] = sampleInterval;
            sensorWard[id]=ward;
        }
    }
    auto loss = CreateObject<MatrixPropagationLossModel>();
    loss->SetDefaultLoss(200.);
    std::map<LinkKey,std::map<int,double>> linkLosses;
    std::map<LinkKey,uint32_t> linkWards;
    std::string edgeLine; std::getline(geometry,edgeLine);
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
    receiver.associatedAp = associated;
    receiver.stationSinrSum.assign(stations, 0.);
    receiver.stationSinrSamples.assign(stations, 0);
    std::ofstream eventFile;
    if (!eventPath.empty())
    {
        eventFile.open(eventPath);
        if (!eventFile)
        {
            std::cerr << "Cannot create packet event file\n";
            return 2;
        }
        eventFile << "event,station,sequence,generation_s,server_receive_s,age_s,tx_power_dbm\n";
    }
    std::vector<Ipv4Address> stationIp(stations);
    std::vector<Ptr<WifiPhy>> radioPhys;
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
            radioPhys.push_back(apDevice->GetPhy());
            apDevice->GetPhy()->TraceConnectWithoutContext("MonitorSnifferRx",
                MakeBoundCallback(&MonitorRxForAp, &receiver, ap));
        }
        mac.SetType("ns3::StaWifiMac", "Ssid", SsidValue(ssid), "ActiveProbing", BooleanValue(false));
        std::vector<uint32_t> group;
        for (uint32_t id = 0; id < stations; ++id)
        {
            if (associated[id] == ap)
            {
                group.push_back(id);
                const auto device = wifi.Install(phy, mac, NodeContainer(sensors.Get(id)));
                auto sensorDevice = DynamicCast<WifiNetDevice>(device.Get(0));
                receiver.stationByMac[Mac48Address::ConvertFrom(sensorDevice->GetAddress())] = id;
                radioPhys.push_back(sensorDevice->GetPhy());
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
        stream.ward = sensorWard[id];
        stream.owner = controlFd >= 0 ? &receiver : nullptr;
        stream.eventFile = eventPath.empty() ? nullptr : &eventFile;
        stream.sender = sender;
        stream.interval = sensorIntervals[id];
        stream.txPowerDbm = powerDbm;
        stream.generationStop = 1. + duration;
        if (sensorEnabled[id])
        {
            const double stationInterval = sensorIntervals[id];
            stream.nextSend = Simulator::Schedule(Seconds(1. + staggerFraction * stationInterval * id / stations),
                                                   &Send, sender, &stream, bytes);
        }
    }
    ControlTick control;
    control.receiver=&receiver; control.phys=radioPhys; control.fd=controlFd;
    control.period=controlInterval; control.interval=interval; control.powerDbm=powerDbm;
    control.staggerFraction=staggerFraction; control.bytes=bytes;
    control.linkLosses=linkLosses; control.linkWards=linkWards; control.propagation=loss;
    for(uint32_t id=0;id<nodes.GetN();++id)control.nodes.push_back(nodes.Get(id));
    control.sensorWards=sensorWard;
    for (auto& [address, stream]: receiver.streams) control.streams.push_back(&stream);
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
    std::cout << "]}\n";
    Simulator::Destroy();
}
