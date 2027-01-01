import pytest

from factory.network import (
    NETWORK_HOST,
    PROBE_INTERVAL_SECONDS,
    WAIT_LIMIT_SECONDS,
    NetworkUnavailable,
    wait_for_network,
)


class FakeClock:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def test_resolution_immediately_continues_without_sleeping():
    clock = FakeClock()
    probes = []

    def probe(host):
        probes.append(host)
        return "140.82.114.4"

    wait_for_network(probe=probe, sleep=clock.sleep, clock=clock.clock)

    assert probes == [NETWORK_HOST]
    assert clock.sleeps == []


def test_resolution_on_the_third_probe_waits_two_intervals():
    clock = FakeClock()
    probes = []
    outcomes = [OSError("unresolved"), OSError("unresolved"), "140.82.114.4"]

    def probe(host):
        probes.append(host)
        outcome = outcomes[len(probes) - 1]
        if isinstance(outcome, OSError):
            raise outcome
        return outcome

    wait_for_network(probe=probe, sleep=clock.sleep, clock=clock.clock)

    assert probes == [NETWORK_HOST] * 3
    assert clock.sleeps == [PROBE_INTERVAL_SECONDS] * 2
    assert clock.now == 2 * PROBE_INTERVAL_SECONDS


def test_resolution_never_succeeding_hits_the_fixed_five_minute_limit():
    clock = FakeClock()
    probes = []

    def probe(host):
        probes.append(host)
        raise OSError("unresolved")

    with pytest.raises(NetworkUnavailable):
        wait_for_network(probe=probe, sleep=clock.sleep, clock=clock.clock)

    assert WAIT_LIMIT_SECONDS == 300
    assert PROBE_INTERVAL_SECONDS == 5
    assert sum(clock.sleeps) == WAIT_LIMIT_SECONDS
    assert set(clock.sleeps) == {PROBE_INTERVAL_SECONDS}
    assert len(probes) == len(clock.sleeps) + 1
