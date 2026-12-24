"""The game cannot run in CI, so at least make sure every module imports and the bot constructs."""


def test_bot_constructs():
    from bot.main import BulwarkBot

    bot = BulwarkBot()
    assert bot.NAME == "Bulwark"
    assert bot.reserved_workers == set()


def test_once_a_second_also_when_steps_skip_frames():
    from types import SimpleNamespace

    from bot.main import BulwarkBot

    bot = BulwarkBot()
    for first, step in ((0, 2), (1, 2), (1, 3), (0, 5)):    # step by step; normal game speed, with fast and slow steps
        bot._second, fired = -1, 0
        for loop in range(first, 22 * 20, step):
            bot.state = SimpleNamespace(game_loop=loop)
            bot._tick()
            fired += bot.new_second
        assert fired == 20


def test_launcher_imports():
    import run  # noqa: F401
