/*
 * Copyright (c) 2009, 2010 MIRKO BANCHI
 *
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * Author: Mirko Banchi <mk.banchi@gmail.com>
 */

#include "block-ack-manager.h"

#include "ctrl-headers.h"
#include "mac-rx-middle.h"
#include "mgt-action-headers.h"
#include "qos-utils.h"
#include "wifi-mac-queue.h"
#include "wifi-tx-vector.h"
#include "wifi-utils.h"

#include "ns3/log.h"
#include "ns3/simulator.h"

#include <algorithm>
#include <optional>


#include <fstream>
#include <cstdlib>
#include <unistd.h>
#include <iomanip>
static std::ofstream* HospitalBaFile() {
 static std::ofstream* f=[]()->std::ofstream* {const char* d=std::getenv("HOSPITAL_BA_TRACE_DIR");if(!d)return nullptr;
 auto* o=new std::ofstream(std::string(d)+"/ba-originator-"+std::to_string(getpid())+".csv");*o<<std::unitbuf;*o<<"time_s,event,from,to,tid,seq,win,buffered,detail\n";return o;}();return f;
}

namespace ns3 {
NS_LOG_COMPONENT_DEFINE("HospitalInterposeblock-ack-manager");
void
BlockAckManager::NotifyDiscardedMpdu(Ptr<const WifiMpdu> mpdu)
{
    NS_LOG_FUNCTION(this << *mpdu);
    if (!mpdu->GetHeader().IsQosData())
    {
        NS_LOG_DEBUG("Not a QoS Data frame");
        return;
    }

    if(auto* f=HospitalBaFile()) *f<<std::setprecision(12)<<Simulator::Now().GetSeconds()<<",discard,"<<mpdu->GetHeader().GetAddr2()<<','<<mpdu->GetHeader().GetAddr1()<<','<<unsigned(mpdu->GetHeader().GetQosTid())<<','<<mpdu->GetHeader().GetSequenceNumber()<<",,,retry="<<mpdu->GetHeader().IsRetry()<<" inflight="<<mpdu->IsInFlight()<<"\n";
    if (!mpdu->GetHeader().IsRetry() && !mpdu->IsInFlight())
    {
        NS_LOG_DEBUG("This frame has never been transmitted");
        return;
    }

    const auto recipient = mpdu->GetOriginal()->GetHeader().GetAddr1();
    const auto tid = mpdu->GetHeader().GetQosTid();
    if (!recipient.IsGroup())
    {
        auto it = GetOriginatorBaAgreement(recipient, tid);
        HandleDiscardedMpdu(mpdu, it);
    }
    else
    {
        const auto groupAddress = mpdu->GetOriginal()->GetHeader().GetAddr1();
        for (auto it = m_originatorAgreements.begin(); it != m_originatorAgreements.end(); ++it)
        {
            if (it->first.second != tid || !it->second.first.GetGcrGroupAddress().has_value() ||
                it->second.first.GetGcrGroupAddress().value() != groupAddress)
            {
                continue;
            }
            HandleDiscardedMpdu(mpdu, it);
        }
    }
}
void
BlockAckManager::HandleDiscardedMpdu(Ptr<const WifiMpdu> mpdu, OriginatorAgreementsI iter)
{
    if(auto* f=HospitalBaFile()) *f<<std::setprecision(12)<<Simulator::Now().GetSeconds()<<",discard_agreement,"<<mpdu->GetHeader().GetAddr2()<<','<<mpdu->GetHeader().GetAddr1()<<','<<unsigned(mpdu->GetHeader().GetQosTid())<<','<<mpdu->GetHeader().GetSequenceNumber()<<",,,exists="<<(iter!=m_originatorAgreements.end())<<" established="<<(iter!=m_originatorAgreements.end() && iter->second.first.IsEstablished())<<"\n";
    if (iter == m_originatorAgreements.end() || !iter->second.first.IsEstablished())
    {
        NS_LOG_DEBUG("No established Block Ack agreement");
        return;
    }

    auto& [baAgreement, packetQueue] = iter->second;
    if (const auto currStartingSeq = baAgreement.GetStartingSequence();
        QosUtilsIsOldPacket(currStartingSeq, mpdu->GetHeader().GetSequenceNumber()))
    {
        NS_LOG_DEBUG("Discarded an old frame");
        return;
    }

    // actually advance the transmit window
    baAgreement.NotifyDiscardedMpdu(mpdu);

    // remove old MPDUs from the EDCA queue and from the in flight queue
    // (including the given MPDU which became old after advancing the transmit window)
    for (auto mpduIt = iter->second.second.begin(); mpduIt != iter->second.second.end();)
    {
        if (baAgreement.GetDistance((*mpduIt)->GetHeader().GetSequenceNumber()) >=
            SEQNO_SPACE_HALF_SIZE)
        {
            NS_LOG_DEBUG("Dropping old MPDU: " << **mpduIt);
            m_queue->DequeueIfQueued({*mpduIt});
            if (!m_droppedOldMpduCallback.IsNull())
            {
                m_droppedOldMpduCallback(*mpduIt);
            }
            mpduIt = packetQueue.erase(mpduIt);
        }
        else
        {
            break; // MPDUs are in increasing order of sequence number in the in flight queue
        }
    }

    // schedule a BlockAckRequest
    const auto [recipient, tid] = iter->first;
    NS_LOG_DEBUG("Schedule a Block Ack Request for agreement (" << recipient << ", " << +tid
                                                                << ")");

    WifiMacHeader hdr;
    hdr.SetType(WIFI_MAC_CTL_BACKREQ);
    hdr.SetAddr1(recipient);
    hdr.SetAddr2(mpdu->GetOriginal()->GetHeader().GetAddr2());
    hdr.SetDsNotTo();
    hdr.SetDsNotFrom();
    hdr.SetNoRetry();
    hdr.SetNoMoreFragments();

    ScheduleBar(GetBlockAckReqHeader(recipient, tid, baAgreement.GetGcrGroupAddress()), hdr);
}
}
