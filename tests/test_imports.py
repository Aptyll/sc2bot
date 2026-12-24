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


def test_late_looks_are_counted_only_at_normal_speed():
    from types import SimpleNamespace

    from bot.main import BulwarkBot

    for realtime, late in ((True, 1), (False, 0)):
        bot = BulwarkBot()
        bot.realtime, bot.client = realtime, SimpleNamespace(game_step=2)
        for loop in (0, 2, 4, 9, 11):
            bot.state = SimpleNamespace(game_loop=loop)
            bot._tick()
        assert bot.late_looks == late


def test_a_bug_in_any_part_does_not_end_the_game(monkeypatch):
    """python-sc2 gives up on the first error that reaches it."""
    import asyncio
    from types import SimpleNamespace

    from sc2.ids.unit_typeid import UnitTypeId as U

    from bot.main import BulwarkBot

    def broken(*args):
        raise RuntimeError("a bug")

    monkeypatch.delenv("BULWARK_STRICT", raising=False)
    bot = BulwarkBot()
    bot._initialize_variables()
    bot.state = SimpleNamespace(game_loop=22 * 90)
    parts = {"templar": "merge", "army": "step", "prism": "step", "scouting": "step", "recon": "step", "hunters": "step",
             "third_base": "step", "safety": "step", "economy": "step", "macro": "step", "defense": "step", "dodge": "step",
             "buried": "update"}
    for name, step in parts.items():
        setattr(getattr(bot, name), step, broken)
        setattr(getattr(bot, name), "on_unit_destroyed", broken)
    bot.scouting.update_memory = bot.army.produce = bot.macro.last_probes = bot.prism.on_nexus_complete = broken
    bot._plan_midgame = bot.stats = broken
    asyncio.run(bot.on_step(0))
    assert set(bot.errors) == set(parts) | {"memory", "midgame", "reserve", "production", "stats"}

    bot.errors.clear()
    bot.scouting.units = None
    asyncio.run(bot.on_unit_destroyed(7))
    asyncio.run(bot.on_building_construction_complete(SimpleNamespace(type_id=U.NEXUS)))
    assert set(bot.errors) == {"count_loss", "army_loss", "economy_loss", "scouting_loss", "safety_loss", "recon_loss", "prism_loss", "buried_loss",
                               "prism"}


def test_launcher_imports():
    import run  # noqa: F401
