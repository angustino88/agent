from src.core.sequence import next_sequence


def test_numbers_follow_the_clock_and_always_increase():
    assert next_sequence(0, 1000.0) == 1_000_000
    assert next_sequence(1_000_000, 1000.0) == 1_000_001
    assert next_sequence(1_060_000, 1000.0) == 1_060_001  # a small step back of the clock


def test_a_number_from_a_clock_that_was_far_ahead_is_not_continued():
    assert next_sequence(1_000_000 + 24 * 3600 * 1000, 1000.0) == 1_000_000
