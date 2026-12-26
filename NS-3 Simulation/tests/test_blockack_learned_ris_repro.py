"""Regression test for the ns-3 'No existing Block Ack agreement' abort under learned-RIS DQN.

Root cause (fixed 24 Dec 2026):
  BlockAckManager::DestroyOriginatorAgreement() did not remove (recipient, tid) from
  m_sendBarIfDataQueued, and HtFrameExchangeManager::GetBar() did not verify that the
  agreement returned by GetSendBarIfDataQueuedList() was established before calling
  PrepareBlockAckRequest(). A subsequent ADDBA/BAR attempt could return a BAR whose
  agreement was not established, causing WifiMac::GetBaTypeAsOriginator() to abort at
  wifi-mac.cc:1935.

Opt-in (about 50 s of ns-3): set HOSPITAL_SLOW_TESTS=1.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CKPT = ROOT / "outputs/dqn-ddm-correction-20261224/trained-150ep-doubleq/dqn/agent.pt"


@pytest.mark.skipif(os.environ.get("HOSPITAL_SLOW_TESTS") != "1" or not CKPT.exists(),
                    reason="slow ns-3 reproduction; set HOSPITAL_SLOW_TESTS=1")
def test_learned_ris_dqn_seed_97301_completes(tmp_path):
    run = subprocess.run(
        [sys.executable, "-I", str(ROOT / "outputs/preliminary-training-20261224/eval_ns3.py"),
         "--controller", "dqn", "--agent-dir", str(CKPT.parent), "--ris-policy", "controller",
         "--seeds", "97301", "--sampling-override", "1.0", "--out", str(tmp_path / "out")],
        cwd=ROOT, capture_output=True, text=True, timeout=600)
    assert run.returncode == 0, run.stderr[-400:]
