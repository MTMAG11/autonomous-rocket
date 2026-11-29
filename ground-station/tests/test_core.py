import time

from groundstation.comms.manager import LinkState
from groundstation.comms.simulated import SimulatedTransport
from groundstation.core import GroundStationCore
from groundstation.diagnostics.engine import CheckState


def wait_for(core, cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        core.pump()
        if cond():
            return True
        time.sleep(0.02)
    return False


def checks(core):
    return {c.key: c for c in core.checks}


def make(sim=None):
    core = GroundStationCore()
    sim = sim or SimulatedTransport()
    core.link.connect(lambda: sim)
    return core, sim


def test_sim_connects_and_is_tagged_simulated():
    core, sim = make()
    try:
        assert wait_for(core, lambda: core.link.state == LinkState.CONNECTED
                        and core.store.status is not None)
        assert core.simulated
        assert core.recorder.rows[0][1] == "SIMULATED"
        c = checks(core)
        assert c["bmp"].state == CheckState.VERIFIED and c["bmp"].simulated
        # battery must never be invented
        assert c["battery"].state == CheckState.UNVERIFIED
        assert "no battery" in c["battery"].detail
    finally:
        core.link.disconnect()


def test_stale_detection_preserves_history():
    core, sim = make()
    try:
        assert wait_for(core, lambda: core.store.stats.sensor_rx > 20)
        sim.silence(5)
        assert wait_for(core, lambda: core.link.state == LinkState.STALE, 3)
        n = len(core.store.t)
        assert n > 0 and core.store.series["az"]
        assert checks(core)["link"].state == CheckState.FAILED
        assert checks(core)["bmp"].state == CheckState.UNVERIFIED  # old values are not "live"
    finally:
        core.link.disconnect()


def test_unplug_triggers_reconnect():
    core, sim = make()
    made = []

    def factory():
        t = SimulatedTransport()
        made.append(t)
        return t

    core.link.connect(factory)
    try:
        assert wait_for(core, lambda: core.link.state == LinkState.CONNECTED)
        made[0].unplug()
        assert wait_for(core, lambda: core.link.state != LinkState.CONNECTED, 3)
        assert wait_for(core, lambda: len(made) >= 2 and core.link.state == LinkState.CONNECTED, 8)
        assert core.link.ever_connected
    finally:
        core.link.disconnect()


def test_packet_loss_and_corruption_counted():
    sim = SimulatedTransport(rate_hz=200)
    sim.drop_prob = 0.2
    sim.corrupt_prob = 0.05
    sim.garbage_prob = 0.05
    core, _ = make(sim)
    try:
        assert wait_for(core, lambda: core.store.stats.sensor_rx > 150, 8)
        s = core.store.stats
        assert s.seq_lost > 0 and s.crc_errors > 0
        assert 5 < s.loss_pct < 45
    finally:
        core.link.disconnect()


def test_sensor_fault_and_sd_fault_reported():
    core, sim = make()
    try:
        assert wait_for(core, lambda: core.store.status is not None)
        sim.bmp_fault = True
        sim.sd_fault = True
        assert wait_for(core, lambda: checks(core)["bmp"].state == CheckState.FAILED, 4)
        assert wait_for(core, lambda: checks(core)["sd"].state == CheckState.FAILED, 4)
        assert core.overall.state == CheckState.FAILED
    finally:
        core.link.disconnect()


def test_csv_export(tmp_path):
    core, sim = make()
    try:
        assert wait_for(core, lambda: len(core.recorder) > 10)
    finally:
        core.link.disconnect()
    path = tmp_path / "t.csv"
    n = core.recorder.export(path)
    lines = path.read_text().splitlines()
    assert len(lines) == n + 1 and lines[0].startswith("received_utc,source")
    assert all(",SIMULATED," in ln for ln in lines[1:])
