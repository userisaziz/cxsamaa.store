"""Choosing the salesperson from voiceprint scores."""

import numpy as np

from src.services.voiceprint_roles import (
    choose_salespeople,
    cosine,
    roles_from_scores,
    spans_by_speaker,
)


def test_a_clear_match_picks_that_speaker():
    assert choose_salespeople({"A": 0.91, "B": 0.52}) == {"A"}


def test_two_close_scores_are_not_decisive():
    assert choose_salespeople({"A": 0.80, "B": 0.78}) == {"A", "B"}


def test_a_weak_best_score_is_not_a_match():
    assert choose_salespeople({"A": 0.45, "B": 0.40}) == set()


def test_a_single_speaker_needs_to_clear_the_threshold():
    assert choose_salespeople({"A": 0.8}) == {"A"}
    assert choose_salespeople({"A": 0.3}) == set()


def test_roles_name_the_match_salesperson_and_the_rest_customers():
    roles = roles_from_scores({"A": 0.9, "B": 0.5}, ["A", "B"])
    assert roles["A"]["role"] == "SALESPERSON"
    assert roles["B"]["role"] == "CUSTOMER"
    assert roles["A"]["method"] == "Voiceprint"


def test_an_unclear_result_returns_no_roles():
    assert roles_from_scores({"A": 0.5, "B": 0.5}, ["A", "B"]) == {}


def test_short_turns_are_skipped():
    turns = [
        {"speaker": "A", "start_time": 0.0, "end_time": 0.2},
        {"speaker": "A", "start_time": 1.0, "end_time": 3.0},
    ]
    assert spans_by_speaker(turns) == {"A": [(1.0, 3.0)]}


def test_cosine_of_identical_and_orthogonal_vectors():
    assert cosine(np.array([1.0, 0.0]), np.array([2.0, 0.0])) == 1.0
    assert cosine(np.array([1.0, 0.0]), np.array([0.0, 1.0])) == 0.0


def test_one_person_split_into_two_clusters_is_still_the_salesperson():
    scores = {"A": 0.93, "B": 0.88, "C": 0.52}
    assert choose_salespeople(scores) == {"A", "B"}
    roles = roles_from_scores(scores, ["A", "B", "C"])
    assert roles["A"]["role"] == roles["B"]["role"] == "SALESPERSON"
    assert roles["C"]["role"] == "CUSTOMER"


def test_a_customer_too_close_to_the_match_makes_it_unclear():
    assert choose_salespeople({"A": 0.70, "B": 0.62}) == {"A", "B"}
    assert choose_salespeople({"A": 0.62, "B": 0.59}) == set()
