import asyncio
import logging
import threading

import pytest

from app.config import Settings
from app.sessions import (
    InvalidSessionIdError, MultipleWorkersError, SessionManager, SessionNotFoundError, build_session_manager,
    ensure_single_worker, run_cleanup_loop,
)
from app.sessions.manager import SESSION_ID_PATTERN

pytestmark = pytest.mark.anyio


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def advance(self, minutes=0.0, seconds=0.0):
        self.t += minutes * 60 + seconds


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def mgr(clock):
    return SessionManager(max_turns=10, expiry_minutes=30, max_sessions=100, clock=clock)


def turn(m, sid, n=1, **kw):
    for i in range(n):
        m.record_turn(sid, user=f"user {i}", assistant=f"assistant {i}", **kw)


# ---------------- creation and identity ----------------
def test_new_session_has_a_strong_unique_id_and_empty_history(mgr):
    info = mgr.resolve(None)
    assert info.created and not info.expired_previous
    assert SESSION_ID_PATTERN.fullmatch(info.session_id) and len(info.session_id) == 32     # 192 bits, url-safe
    assert mgr.history(info.session_id) == []


def test_session_ids_are_unique_and_unpredictable(clock):
    m = SessionManager(max_sessions=5000, clock=clock)
    ids = {m.resolve(None).session_id for _ in range(2000)}
    assert len(ids) == 2000


def test_a_live_id_continues_the_same_session(mgr):
    first = mgr.resolve(None)
    again = mgr.resolve(first.session_id)
    assert again.session_id == first.session_id and not again.created and not again.expired_previous
    assert mgr.count() == 1


def test_an_unknown_but_well_formed_id_is_never_adopted(mgr):
    supplied = "A" * 32
    info = mgr.resolve(supplied)
    assert info.created and info.expired_previous and info.session_id != supplied
    with pytest.raises(SessionNotFoundError):
        mgr.history(supplied)                                   # session fixation is impossible


@pytest.mark.parametrize("bad", ["", "short", "a" * 19, "a" * 65, "has space " * 3, "../../etc/passwd/xxxxxx", "ünïcödé" * 4, "a;b" * 10, None.__class__])
def test_malformed_ids_are_rejected_everywhere(mgr, bad):
    for call in (mgr.resolve, mgr.history, mgr.reset, mgr.end):
        with pytest.raises(InvalidSessionIdError):
            call(bad)
    with pytest.raises(InvalidSessionIdError):
        mgr.record_turn(bad, user="u", assistant="a")


# ---------------- turns and the sliding window ----------------
def test_turns_are_returned_oldest_first_with_all_fields(mgr):
    sid = mgr.resolve(None).session_id
    mgr.record_turn(sid, user="Which kettles?", assistant="K200 and K350.", faq_ids=["K1", "K2"], entities=["Brewmate K200", "Brewmate K350"])
    mgr.record_turn(sid, user="Price of the second one?", assistant="₹2,299.", faq_ids=["K2"], entities=["Brewmate K350"])
    h = mgr.history(sid)
    assert [t.user for t in h] == ["Which kettles?", "Price of the second one?"]
    assert h[0].faq_ids == ["K1", "K2"] and h[0].entities == ["Brewmate K200", "Brewmate K350"] and h[1].assistant == "₹2,299."


@pytest.mark.parametrize("recorded,kept_first", [(1, 0), (9, 0), (10, 0), (11, 1), (15, 5), (100, 90)])
def test_only_the_last_ten_complete_turns_are_active(mgr, recorded, kept_first):
    sid = mgr.resolve(None).session_id
    for i in range(recorded):
        mgr.record_turn(sid, user=f"u{i}", assistant=f"a{i}")
    h = mgr.history(sid)
    assert len(h) == min(recorded, 10)
    assert [t.user for t in h] == [f"u{i}" for i in range(kept_first, recorded)]           # exact window, order preserved


def test_window_size_is_configurable_and_memory_is_bounded(clock):
    m = SessionManager(max_turns=3, clock=clock)
    sid = m.resolve(None).session_id
    for i in range(1000):
        m.record_turn(sid, user=f"u{i}", assistant="a")
    assert [t.user for t in m.history(sid)] == ["u997", "u998", "u999"]
    one = SessionManager(max_turns=1, clock=clock)
    s1 = one.resolve(None).session_id
    one.record_turn(s1, user="first", assistant="a"); one.record_turn(s1, user="second", assistant="a")
    assert [t.user for t in one.history(s1)] == ["second"]


@pytest.mark.parametrize("user,assistant", [("", "a"), ("  ", "a"), ("u", ""), ("u", "   ")])
def test_incomplete_turns_are_refused(mgr, user, assistant):
    sid = mgr.resolve(None).session_id
    with pytest.raises(ValueError):
        mgr.record_turn(sid, user=user, assistant=assistant)
    assert mgr.history(sid) == []


def test_faq_ids_and_entities_are_cleaned_and_capped(mgr):
    sid = mgr.resolve(None).session_id
    mgr.record_turn(sid, user="u", assistant="a", faq_ids=[" F1 ", "F1", "", "  ", "F2"] + [f"X{i}" for i in range(40)], entities=["E1", "E1", " ", "e" * 500] + [f"E{i}" for i in range(2, 30)])
    t = mgr.history(sid)[0]
    assert t.faq_ids[:2] == ["F1", "F2"] and len(t.faq_ids) == 20 and len(set(t.faq_ids)) == 20
    assert t.entities[0] == "E1" and len(t.entities) == 10 and all(len(e) <= 120 for e in t.entities)


def test_returned_history_is_a_copy(mgr):
    sid = mgr.resolve(None).session_id
    mgr.record_turn(sid, user="u", assistant="a", entities=["E"])
    h = mgr.history(sid)
    h[0].user = "TAMPERED"; h[0].entities.append("X"); h.clear()
    again = mgr.history(sid)
    assert len(again) == 1 and again[0].user == "u" and again[0].entities == ["E"]


# ---------------- isolation ----------------
def test_sessions_never_share_messages_entities_or_faq_references(mgr):
    a, b = mgr.resolve(None).session_id, mgr.resolve(None).session_id
    assert a != b
    mgr.record_turn(a, user="secret question A", assistant="answer A", faq_ids=["FA"], entities=["Product A"])
    assert mgr.history(b) == []                                                    # a new session starts empty
    mgr.record_turn(b, user="question B", assistant="answer B", faq_ids=["FB"], entities=["Product B"])
    ha, hb = mgr.history(a), mgr.history(b)
    assert [t.user for t in ha] == ["secret question A"] and [t.user for t in hb] == ["question B"]
    assert ha[0].entities == ["Product A"] and hb[0].faq_ids == ["FB"]


def test_reset_or_end_of_one_session_leaves_others_untouched(mgr):
    a, b, c = (mgr.resolve(None).session_id for _ in range(3))
    for s in (a, b, c):
        turn(mgr, s, 2)
    assert mgr.reset(a) and mgr.end(b)
    assert mgr.history(a) == [] and len(mgr.history(c)) == 2
    with pytest.raises(SessionNotFoundError):
        mgr.history(b)


# ---------------- reset and end ----------------
def test_reset_clears_the_context_but_keeps_the_session(mgr):
    sid = mgr.resolve(None).session_id
    turn(mgr, sid, 4, faq_ids=["F1"], entities=["E"])
    assert mgr.reset(sid) is True
    assert mgr.history(sid) == []
    info = mgr.resolve(sid)
    assert info.session_id == sid and not info.created                              # same id still valid
    turn(mgr, sid, 1)
    assert len(mgr.history(sid)) == 1                                               # and it works normally afterwards


def test_reset_of_a_missing_session_is_false_not_an_error(mgr):
    assert mgr.reset("Z" * 32) is False


def test_end_deletes_the_session(mgr):
    sid = mgr.resolve(None).session_id
    assert mgr.end(sid) is True and mgr.end(sid) is False
    with pytest.raises(SessionNotFoundError):
        mgr.history(sid)
    again = mgr.resolve(sid)
    assert again.created and again.expired_previous and again.session_id != sid


# ---------------- expiry ----------------
def test_session_expires_exactly_at_the_idle_limit(mgr, clock):
    sid = mgr.resolve(None).session_id
    turn(mgr, sid)
    clock.advance(minutes=29, seconds=59)
    assert len(mgr.history(sid)) == 1                                                # still alive 1 s before the limit
    clock.advance(seconds=1)                                                         # now idle for exactly 30 minutes
    with pytest.raises(SessionNotFoundError):
        mgr.history(sid)


def test_activity_extends_the_session_but_reading_history_does_not(mgr, clock):
    sid = mgr.resolve(None).session_id
    clock.advance(minutes=20); mgr.resolve(sid)                                      # chat request: refreshes
    clock.advance(minutes=20); turn(mgr, sid)                                        # recording a turn: refreshes
    clock.advance(minutes=20); assert len(mgr.history(sid)) == 1                     # read-only access: does not refresh
    clock.advance(minutes=11)
    with pytest.raises(SessionNotFoundError):
        mgr.history(sid)


def test_expired_sessions_cannot_be_read_written_or_reset_and_are_replaced_on_resolve(mgr, clock):
    sid = mgr.resolve(None).session_id
    turn(mgr, sid, 3)
    clock.advance(minutes=31)
    with pytest.raises(SessionNotFoundError):
        mgr.record_turn(sid, user="u", assistant="a")
    assert mgr.reset(sid) is False
    info = mgr.resolve(sid)
    assert info.created and info.expired_previous and info.session_id != sid
    assert mgr.history(info.session_id) == []                                        # nothing carried over from the old session


def test_cleanup_removes_only_expired_sessions(mgr, clock):
    old = [mgr.resolve(None).session_id for _ in range(3)]
    clock.advance(minutes=25)
    young = mgr.resolve(None).session_id
    clock.advance(minutes=10)                                                        # old are 35 min idle, young 10
    assert mgr.count() == 4 and mgr.cleanup_expired() == 3 and mgr.count() == 1
    assert mgr.cleanup_expired() == 0
    assert mgr.history(young) == []
    for s in old:
        with pytest.raises(SessionNotFoundError):
            mgr.history(s)


def test_expiry_is_configurable(clock):
    m = SessionManager(expiry_minutes=1, clock=clock)
    sid = m.resolve(None).session_id
    clock.advance(seconds=59); assert m.history(sid) == []
    clock.advance(seconds=1)
    with pytest.raises(SessionNotFoundError):
        m.history(sid)


# ---------------- capacity ----------------
def test_capacity_evicts_expired_first_then_the_least_recently_active(clock):
    m = SessionManager(max_sessions=3, expiry_minutes=30, clock=clock)
    a, b, c = (m.resolve(None).session_id for _ in range(3))
    clock.advance(minutes=1); m.resolve(a)                                           # a is now the most recent
    clock.advance(minutes=1); m.resolve(c)                                           # order of activity: b (oldest), a, c
    d = m.resolve(None).session_id                                                   # full: evicts b
    assert m.count() == 3
    with pytest.raises(SessionNotFoundError):
        m.history(b)
    assert all(m.history(s) == [] for s in (a, c, d))
    clock.advance(minutes=40)                                                        # everything expired
    e = m.resolve(None).session_id
    assert m.count() == 1 and m.history(e) == []                                     # expired ones were removed, not live ones


def test_the_count_never_exceeds_the_cap(clock):
    m = SessionManager(max_sessions=50, clock=clock)
    for _ in range(500):
        m.resolve(None)
    assert m.count() == 50


# ---------------- concurrency ----------------
async def test_messages_in_the_same_session_are_serialised(mgr):
    sid = mgr.resolve(None).session_id
    order = []

    async def message(name, delay):
        async with mgr.session_lock(sid):
            order.append(f"start {name}")
            await asyncio.sleep(delay)
            order.append(f"end {name}")

    await asyncio.gather(message("A", 0.05), message("B", 0.0))
    assert order == ["start A", "end A", "start B", "end B"]                         # B waited for A to finish


async def test_different_sessions_do_not_block_each_other(mgr):
    a, b = mgr.resolve(None).session_id, mgr.resolve(None).session_id
    order = []

    async def message(sid, name, delay):
        async with mgr.session_lock(sid):
            order.append(f"start {name}"); await asyncio.sleep(delay); order.append(f"end {name}")

    await asyncio.gather(message(a, "A", 0.05), message(b, "B", 0.0))
    assert order == ["start A", "start B", "end B", "end A"]


async def test_locking_a_missing_session_fails(mgr):
    with pytest.raises(SessionNotFoundError):
        async with mgr.session_lock("Q" * 32):
            pass


def test_concurrent_threads_keep_the_store_consistent(clock):
    m = SessionManager(max_turns=5, max_sessions=1000, clock=clock)
    ids = [m.resolve(None).session_id for _ in range(20)]

    def work(sid):
        for i in range(200):
            m.record_turn(sid, user=f"u{i}", assistant="a")

    threads = [threading.Thread(target=work, args=(s,)) for s in ids]
    [t.start() for t in threads]; [t.join() for t in threads]
    assert m.count() == 20 and all([t.user for t in m.history(s)] == [f"u{i}" for i in range(195, 200)] for s in ids)


# ---------------- maintenance ----------------
async def test_cleanup_loop_removes_expired_sessions_and_survives_errors(clock, caplog, monkeypatch):
    m = SessionManager(expiry_minutes=1, clock=clock)
    sid = m.resolve(None).session_id
    clock.advance(minutes=2)
    calls = {"n": 0}
    real = m.cleanup_expired

    def flaky():
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("simulated failure")
        return real()

    monkeypatch.setattr(m, "cleanup_expired", flaky)
    caplog.set_level(logging.ERROR, logger="nio.sessions")
    task = asyncio.create_task(run_cleanup_loop(m, 0.02))
    await asyncio.sleep(0.15)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert calls["n"] >= 2 and m.count() == 0                                        # the second run succeeded after the failure
    assert "session cleanup failed" in caplog.text and sid not in caplog.text


@pytest.mark.parametrize("value,ok", [(None, True), ("", True), ("1", True), ("2", False), ("8", False), (" 4 ", False), ("abc", True), ("0", True)])
def test_single_worker_guard(value, ok):
    env = {} if value is None else {"WEB_CONCURRENCY": value}
    if ok:
        ensure_single_worker(env)
    else:
        with pytest.raises(MultipleWorkersError, match="one backend worker"):
            ensure_single_worker(env)


# ---------------- logging and configuration ----------------
def test_logs_never_contain_the_session_id_or_message_text(mgr, caplog):
    caplog.set_level(logging.DEBUG, logger="nio")
    sid = mgr.resolve(None).session_id
    mgr.record_turn(sid, user="my very private question", assistant="a private answer")
    mgr.reset(sid); mgr.end(sid)
    assert sid not in caplog.text and "private" not in caplog.text and "created" in caplog.text


def test_settings_defaults_and_validation():
    from pydantic import ValidationError

    s = Settings()
    assert (s.session_expiry_minutes, s.session_max_count, s.max_conversation_turns) == (30, 5000, 10)
    for bad in ({"session_expiry_minutes": 0}, {"session_max_count": 0}, {"session_cleanup_interval_seconds": 0}, {"max_conversation_turns": 0}):
        with pytest.raises(ValidationError):
            Settings(**bad)
    m = build_session_manager(Settings(session_expiry_minutes=5, max_conversation_turns=3, session_max_count=7))
    sid = m.resolve(None).session_id
    turn(m, sid, 6)
    assert len(m.history(sid)) == 3


@pytest.mark.parametrize("kw", [{"max_turns": 0}, {"expiry_minutes": 0}, {"max_sessions": 0}])
def test_manager_rejects_nonsensical_limits(kw):
    with pytest.raises(ValueError):
        SessionManager(**kw)


def test_mixed_language_turns_round_trip_exactly_inside_one_session(mgr):
    sid = mgr.resolve(None).session_id
    turns = [  # invented kettle-store conversation
        ("How long is the Brewmate K200 warranty?", "The Brewmate K200 has a 2-year warranty.", ["K01"], ["Brewmate K200"]),
        ("Explain this in Telugu.", "Brewmate K200 కు 2 సంవత్సరాల వారంటీ ఉంది.", ["K01"], []),
        ("हिंदी में भी बताइए", "Brewmate K200 पर 2 साल की वारंटी मिलती है।", ["K01"], []),
        ("Mujhe Hinglish mein batao ₹1,50,000 wala", "Warranty 2 saal ki hai.\nSecond line.", [], ["₹1,50,000"]),
        ("Brewmate K350 price enta?", "Brewmate K350 price ₹2,299.", ["K02"], ["Brewmate K350"]),
    ]
    for user, assistant, faq, ents in turns:
        mgr.record_turn(sid, user=user, assistant=assistant, faq_ids=faq, entities=ents)
    h = mgr.history(sid)
    assert [(t.user, t.assistant, t.faq_ids, t.entities) for t in h] == [(u, a, f, e) for u, a, f, e in turns]   # byte-for-byte
