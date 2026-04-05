import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.common.enums import CandidateClass
from src.common.schemas import Layer6CandidateState
from src.layer6_candidate.age import (
    DORMANT_MAX_LIFETIME,
    OBSERVATIONAL_MAX_LIFETIME,
    increment_age,
)


def _s(cls, obs=0, dorm=0, eligible=False, bar=0):
    return Layer6CandidateState(
        candidate_class=cls,
        observational_age=obs,
        dormant_age=dorm,
        dormant_reactivation_eligible=eligible,
        bar_index_created=bar,
    )


def test_constants_constraint():
    assert DORMANT_MAX_LIFETIME >= OBSERVATIONAL_MAX_LIFETIME
    assert OBSERVATIONAL_MAX_LIFETIME == 3
    assert DORMANT_MAX_LIFETIME == 5


def test_observational_age_increments():
    s = _s(CandidateClass.OBSERVATIONAL, obs=0)
    s2 = increment_age(s)
    assert s2.observational_age == 1
    assert s2.dormant_age == 0


def test_dormant_age_increments():
    s = _s(CandidateClass.DORMANT, dorm=2)
    s2 = increment_age(s)
    assert s2.dormant_age == 3
    assert s2.observational_age == 0


def test_active_no_age_increment():
    s = _s(CandidateClass.ACTIVE, obs=0, dorm=0)
    s2 = increment_age(s)
    assert s2.observational_age == 0
    assert s2.dormant_age == 0


def test_none_no_age_increment():
    s = _s(CandidateClass.NONE)
    s2 = increment_age(s)
    assert s2.observational_age == 0
    assert s2.dormant_age == 0


def test_observational_age_does_not_affect_dormant_counter():
    s = _s(CandidateClass.OBSERVATIONAL, obs=2, dorm=4)
    s2 = increment_age(s)
    assert s2.observational_age == 3
    assert s2.dormant_age == 4  # unchanged


def test_dormant_age_does_not_affect_observational_counter():
    s = _s(CandidateClass.DORMANT, obs=2, dorm=1)
    s2 = increment_age(s)
    assert s2.dormant_age == 2
    assert s2.observational_age == 2  # unchanged


def test_age_starts_at_zero_on_creation_bar():
    s = _s(CandidateClass.OBSERVATIONAL, obs=0)
    assert s.observational_age == 0


def test_multiple_increments_accumulate():
    s = _s(CandidateClass.DORMANT, dorm=0)
    for expected in range(1, 6):
        s = increment_age(s)
        assert s.dormant_age == expected
