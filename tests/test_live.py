import asyncio
import pandas as pd

from api.live import ReplaySource, RollingBuffer, LiveHub, Subscriber, ReconnectPolicy, build_replay_events


def test_replay_speed_multipliers_with_fake_clock():
    now = [10.0]
    events = [{"timestamp": "2025-01-01T00:00:00Z", "kind": "x"},
              {"timestamp": "2025-01-01T00:00:01Z", "kind": "x"}]
    async def run(speed):
        source = ReplaySource(events, speed=speed, clock=lambda: now[0])
        await source.start()
        first, cursor = await source.samples_since(0)
        assert len(first) == 1
        now[0] += 1 / speed
        second, cursor = await source.samples_since(cursor)
        return len(second)
    assert asyncio.run(run(1)) == 1
    now[0] = 10
    assert asyncio.run(run(2)) == 1
    now[0] = 10
    assert asyncio.run(run(5)) == 1


def test_rolling_buffer_catchup_and_retention():
    now = [0.0]
    buffer = RollingBuffer(10, clock=lambda: now[0])
    for i in range(3):
        buffer.publish({"value": i})
        now[0] += 5
    assert [x["value"] for x in buffer.catch_up(after_id=1)] == [1, 2]
    assert [x["value"] for x in buffer.catch_up(seconds=6)] == [2]
    now[0] += 0.1
    assert [x["value"] for x in buffer.catch_up()] == [2]


def test_shared_hub_fanout_bounded_queue_and_reconnect_cursor():
    hub = LiveHub(retention_seconds=60, queue_size=2)
    first, second = hub.subscribe(), hub.subscribe()
    for i in range(3):
        hub.publish({"type": "sample", "n": i})
    assert first.dropped == 1
    assert first.queue.get_nowait()["n"] == 1
    assert second.queue.get_nowait()["n"] == 1
    catchup = hub.buffer.catch_up(after_id=1)
    assert [m["n"] for m in catchup] == [1, 2]
    hub.unsubscribe(first)
    hub.unsubscribe(second)


def test_reconnect_backoff_and_reset():
    policy = ReconnectPolicy(base=1, maximum=3)
    assert [policy.next_delay() for _ in range(5)] == [1, 2, 3, 3, 3]
    policy.reset()
    assert policy.next_delay() == 1


def test_replay_event_builder_handles_missing_and_out_of_order_rows():
    session = {"driver_numbers": {"AAA": 1}, "laps": pd.DataFrame()}
    telemetry = {"AAA": pd.DataFrame([
        {"Date": "2025-01-01T00:00:02Z", "Speed": 200},
        {"Date": "2025-01-01T00:00:01Z", "Throttle": 80},
    ])}
    events = build_replay_events(session, telemetry)
    assert [e["timestamp"] for e in events] == sorted(e["timestamp"] for e in events)
    assert events[0]["payload"]["speed"] is None
    assert events[1]["payload"]["throttle"] is None
