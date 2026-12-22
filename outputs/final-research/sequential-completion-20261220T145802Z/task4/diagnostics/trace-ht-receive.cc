/*
 * Copyright (c) 2020 Universita' degli Studi di Napoli Federico II
 *
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * Author: Stefano Avallone <stavallo@unina.it>
 */

#include "ht-frame-exchange-manager.h"

#include "ht-configuration.h"

#include "ns3/abort.h"
#include "ns3/ap-wifi-mac.h"
#include "ns3/assert.h"
#include "ns3/ctrl-headers.h"
#include "ns3/gcr-manager.h"
#include "ns3/log.h"
#include "ns3/mgt-action-headers.h"
#include "ns3/recipient-block-ack-agreement.h"
#include "ns3/snr-tag.h"
#include "ns3/sta-wifi-mac.h"
#include "ns3/vht-configuration.h"
#include "ns3/wifi-mac-queue.h"
#include "ns3/wifi-net-device.h"
#include "ns3/wifi-utils.h"

#include <array>
#include <optional>

#undef NS_LOG_APPEND_CONTEXT
#define NS_LOG_APPEND_CONTEXT WIFI_FEM_NS_LOG_APPEND_CONTEXT


#include <fstream>
#include <iomanip>
#include <cstdlib>
#include <unistd.h>

namespace ns3 {
NS_LOG_COMPONENT_DEFINE("HospitalHtBarTrace");
void
HtFrameExchangeManager::ReceiveMpdu(Ptr<const WifiMpdu> mpdu,
                                    RxSignalInfo rxSignalInfo,
                                    const WifiTxVector& txVector,
                                    bool inAmpdu)
{
    NS_LOG_FUNCTION(this << *mpdu << rxSignalInfo << txVector << inAmpdu);

    // The received MPDU is either broadcast or addressed to this station
    NS_ASSERT(mpdu->GetHeader().GetAddr1().IsGroup() || mpdu->GetHeader().GetAddr1() == m_self);

    double rxSnr = rxSignalInfo.snr;
    const WifiMacHeader& hdr = mpdu->GetHeader();

    if (hdr.IsCtl())
    {
        if (hdr.IsCts() && m_txTimer.IsRunning() &&
            m_txTimer.GetReason() == WifiTxTimer::WAIT_CTS && m_psdu)
        {
            NS_ABORT_MSG_IF(inAmpdu, "Received CTS as part of an A-MPDU");
            NS_ASSERT(hdr.GetAddr1() == m_self);

            Mac48Address sender = m_psdu->GetAddr1();
            NS_LOG_DEBUG("Received CTS from=" << sender);

            SnrTag tag;
            mpdu->GetPacket()->PeekPacketTag(tag);
            GetWifiRemoteStationManager()->ReportRxOk(sender, rxSignalInfo, txVector);
            GetWifiRemoteStationManager()->ReportRtsOk(m_psdu->GetHeader(0),
                                                       rxSnr,
                                                       txVector.GetMode(),
                                                       tag.Get());

            m_txTimer.Cancel();
            m_channelAccessManager->NotifyCtsTimeoutResetNow();
            ProtectionCompleted();
        }
        else if (hdr.IsBlockAck() && m_txTimer.IsRunning() &&
                 m_txTimer.GetReason() == WifiTxTimer::WAIT_BLOCK_ACK && hdr.GetAddr1() == m_self)
        {
            Mac48Address sender = hdr.GetAddr2();
            NS_LOG_DEBUG("Received BlockAck from=" << sender);
            m_txTimer.GotResponseFrom(sender);

            SnrTag tag;
            mpdu->GetPacket()->PeekPacketTag(tag);

            // notify the Block Ack Manager
            CtrlBAckResponseHeader blockAck;
            mpdu->GetPacket()->PeekHeader(blockAck);
            uint8_t tid = blockAck.GetTidInfo();
            if (blockAck.IsGcr())
            {
                const auto& gcrMembers = m_apMac->GetGcrManager()->GetMemberStasForGroupAddress(
                    blockAck.GetGcrGroupAddress());
                const auto ret = GetBaManager(tid)->NotifyGotGcrBlockAck(
                    m_linkId,
                    blockAck,
                    m_mac->GetMldAddress(sender).value_or(sender),
                    gcrMembers);

                if (ret.has_value())
                {
                    for (const auto& sender : gcrMembers)
                    {
                        GetWifiRemoteStationManager()->ReportAmpduTxStatus(sender,
                                                                           ret->first,
                                                                           ret->second,
                                                                           rxSnr,
                                                                           tag.Get(),
                                                                           m_txParams.m_txVector);
                    }
                }
            }
            else
            {
                const auto [nSuccessful, nFailed] = GetBaManager(tid)->NotifyGotBlockAck(
                    m_linkId,
                    blockAck,
                    m_mac->GetMldAddress(sender).value_or(sender),
                    {tid});

                GetWifiRemoteStationManager()->ReportAmpduTxStatus(sender,
                                                                   nSuccessful,
                                                                   nFailed,
                                                                   rxSnr,
                                                                   tag.Get(),
                                                                   m_txParams.m_txVector);
            }

            // cancel the timer
            m_txTimer.Cancel();
            m_channelAccessManager->NotifyAckTimeoutResetNow();

            // Reset the CW
            m_edca->ResetCw(m_linkId);

            // if this BlockAck was sent in response to a BlockAckReq, dequeue the blockAckReq
            if (m_psdu && m_psdu->GetNMpdus() == 1 && m_psdu->GetHeader(0).IsBlockAckReq())
            {
                DequeuePsdu(m_psdu);
            }
            m_psdu = nullptr;
            TransmissionSucceeded();
        }
        else if (hdr.IsBlockAckReq())
        {
            NS_ASSERT(hdr.GetAddr1() == m_self);
            NS_ABORT_MSG_IF(inAmpdu, "BlockAckReq in A-MPDU is not supported");

            auto sender = hdr.GetAddr2();
            NS_LOG_DEBUG("Received BlockAckReq from=" << sender);

            CtrlBAckRequestHeader blockAckReq;
            mpdu->GetPacket()->PeekHeader(blockAckReq);
            NS_ABORT_MSG_IF(blockAckReq.IsMultiTid(), "Multi-TID BlockAckReq not supported");
            const auto tid = blockAckReq.GetTidInfo();

            auto agreement = m_mac->GetBaAgreementEstablishedAsRecipient(
                sender,
                tid,
                blockAckReq.IsGcr() ? std::optional{blockAckReq.GetGcrGroupAddress()}
                                    : std::nullopt);
            if (!agreement)
            {
                if(const char* dir=std::getenv("HOSPITAL_BAR_TRACE_DIR")) {
                    static std::ofstream f(std::string(dir)+"/bar-"+std::to_string(getpid())+".csv");
                    f<<std::setprecision(12)<<Simulator::Now().GetSeconds()<<','<<sender<<','<<m_self<<','<<unsigned(tid)<<",missing_recipient_agreement\n";f.flush();
                }
                NS_LOG_DEBUG("There's not a valid agreement for this BlockAckReq");
                return;
            }

            GetBaManager(tid)->NotifyGotBlockAckRequest(
                m_mac->GetMldAddress(sender).value_or(sender),
                tid,
                blockAckReq.GetStartingSequence(),
                blockAckReq.IsGcr() ? std::optional{blockAckReq.GetGcrGroupAddress()}
                                    : std::nullopt);

            NS_LOG_DEBUG("Schedule Block Ack");
            Simulator::Schedule(
                m_phy->GetSifs(),
                &HtFrameExchangeManager::SendBlockAck,
                this,
                *agreement,
                hdr.GetDuration(),
                GetWifiRemoteStationManager()->GetBlockAckTxVector(sender, txVector),
                rxSnr,
                blockAckReq.IsGcr() ? std::optional{blockAckReq.GetGcrGroupAddress()}
                                    : std::nullopt);
        }
        else
        {
            // the received control frame cannot be handled here
            QosFrameExchangeManager::ReceiveMpdu(mpdu, rxSignalInfo, txVector, inAmpdu);
        }
        return;
    }

    if (const auto isGroup = IsGroupcast(hdr.GetAddr1());
        hdr.IsQosData() && hdr.HasData() &&
        ((hdr.GetAddr1() == m_self) || (isGroup && (inAmpdu || !mpdu->GetHeader().IsQosNoAck()))))
    {
        const auto tid = hdr.GetQosTid();

        auto agreement = m_mac->GetBaAgreementEstablishedAsRecipient(
            hdr.GetAddr2(),
            tid,
            isGroup ? std::optional{hdr.IsQosAmsdu() ? mpdu->begin()->second.GetDestinationAddr()
                                                     : hdr.GetAddr1()}
                    : std::nullopt);
        if (agreement)
        {
            // a Block Ack agreement has been established
            NS_LOG_DEBUG("Received from=" << hdr.GetAddr2() << " (" << *mpdu << ")");

            GetBaManager(tid)->NotifyGotMpdu(mpdu);

            if (!inAmpdu && hdr.GetQosAckPolicy() == WifiMacHeader::NORMAL_ACK)
            {
                NS_LOG_DEBUG("Schedule Normal Ack");
                Simulator::Schedule(m_phy->GetSifs(),
                                    &HtFrameExchangeManager::SendNormalAck,
                                    this,
                                    hdr,
                                    txVector,
                                    rxSnr);
            }
            return;
        }
        // We let the QosFrameExchangeManager handle QoS data frame not belonging
        // to a Block Ack agreement
    }

    if (hdr.IsMgt() && hdr.IsAction())
    {
        ReceiveMgtAction(mpdu, txVector);
    }

    if (IsGroupcast(hdr.GetAddr1()) && hdr.IsQosData() && hdr.IsQosAmsdu() &&
        !m_mac->GetRobustAVStreamingSupported())
    {
        return;
    }

    QosFrameExchangeManager::ReceiveMpdu(mpdu, rxSignalInfo, txVector, inAmpdu);
}
}
