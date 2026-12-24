from bot.warpin import arrival, is_fast


def test_a_pylon_is_fast_next_to_a_nexus_or_gateway():
    # Measured in the game: 6.96 from a nexus is fast and 7.11 is slow, 6.36 from a gateway is fast and 6.52 is slow.
    assert is_fast((2.5, 6.5), [(0.0, 0.0)], [])
    assert not is_fast((4.5, 5.5), [(0.0, 0.0)], [])
    assert is_fast((4.5, 4.5), [], [(0.0, 0.0)])
    assert not is_fast((0.5, 6.5), [], [(0.0, 0.0)])


def test_a_slow_pylon_must_be_much_closer_to_win():
    assert arrival(30, True) < arrival(0, False)
    assert arrival(40, True) > arrival(5, False)
