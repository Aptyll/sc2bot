"""The game cannot run in CI, so at least make sure every module imports and the bot constructs."""


def test_bot_constructs():
    from bot.main import BulwarkBot

    bot = BulwarkBot()
    assert bot.NAME == "Bulwark"
    assert bot.reserved_workers == set()


def test_launcher_imports():
    import run  # noqa: F401
