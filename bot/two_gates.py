"""A Protoss who starts two gateways early and has no second base yet: units first, our second base later.

Why this exists (2026-12-24). Two of the ladder's ten best bots, negativeZero and Deimos, stayed on one base with 22 to 24 probes
and stood in front of our second base at 3:50 with 1,100 to 1,800 worth of units. We had 800. Our scout had seen the second gateway
at 0:58, but at 1:14 we bought our nexus as always. After that the core came at 1:45, zealots followed for want of anything else, and
until 2:50 one gateway did all the work. A practice opponent with the same build order beat us the same way.

It is no rare opening either: in 100 games between strong human Protoss players two thirds of them start a second gateway by 1:15, and
their second base follows around 3:15.

So with that picture: our second gateway at once, gas, core, then units from both without a break and a robotics facility. Our second
base comes as soon as they have theirs, or from 2:30 on when the money for it lies there. If their army shows up while it is being built
we take the money back. Our army waits on top of our ramp. bot/build_read.py says when (Response.gates_first).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.units import Units

from bot import config
from bot.per_step import per_step

if TYPE_CHECKING:
    from bot.macro import Macro

log = logging.getLogger(__name__)


def one_base_army(time: float) -> float:
    """The most that somebody makes from one base when everything goes into units."""
    at_four, a_second = config.ONE_BASE_ARMY
    return max(0.0, at_four + a_second * (time - 240))


def base_due(time: float, ours: float, theirs: float) -> bool:
    """They came once and still have one base as far as we know. Is our army a match for theirs now?

    Our guess of an army that we have not seen for a while is up to 1.7 times too high this early: nobody has more than one base makes."""
    return ours >= min(theirs, one_base_army(time))


class TwoGates:
    def __init__(self, macro: Macro) -> None:
        self.macro = macro
        self.bot = macro.bot
        self.waited = False         # our second base did wait in this game
        self.paid = False           # the money for it lay there
        self.met = False            # their army came while it was being built, and we took the money back
        self.down = False           # the army has left the ramp for good

    @property
    def on(self) -> bool:
        """Our second base waits. Not in a rush that is even earlier: bot/rush.py knows better then."""
        bot = self.bot
        now = (bot.scouting.read.response.gates_first and self.macro.bases < 2 and not bot.army.rush.imminent
               and bot.time < config.TWO_GATES_UNTIL)
        self.waited = self.waited or now
        return now

    @property
    def above(self) -> bool:
        """The army waits on top of our ramp until they have a second base too, also when ours is finished before.

        This used to end at 5:30. At that second, in a practice game, 2,400 of ours walked down to 3,200 that stood at our natural, and
        25 seconds later 300 were left. So from TWO_GATES_UNTIL on it ends once we are as strong as they are."""
        if self.on:
            return True
        if not self.waited or self.down or not self.bot.scouting.read.response.gates_first or self.bot.army.rush.imminent:
            return False
        army = self.bot.army
        self.down = self.bot.time >= config.TWO_GATES_UNTIL and army.value(army.units()) >= self.bot.scouting.army_estimate()
        return not self.down

    @per_step
    def over(self) -> bool:
        """Our second base has waited long enough, and nobody is on his way to it. It comes before more units now.

        In a practice game we saw theirs at 2:15, and ours came at 4:10: while an attack is expected every unit goes first
        (Rush.units_first), and one stalker of theirs that we knew of held a nexus back for 40 seconds (Rush.weaker)."""
        army, time = self.bot.army, self.bot.time
        lost = self.macro.most_bases >= 2       # we had one, and they shot it down
        if not self.waited or lost and not self.on or army.rush.imminent:
            return False
        ours = army.value(army.units())
        if army.value(army.threats()) >= config.ALARM_SHARE * ours or army.rush.near_ratio < config.RUSH_NEAR_RATIO:
            return False
        if not self.on or time >= config.TWO_GATES_BASE_ANYWAY:
            return True                 # they have theirs, or have had long enough
        if self.met or lost:
            return base_due(time, ours, self.bot.scouting.army_estimate())
        # Two gateways don't use up what one base brings in before the robotics facility stands: 350 to 480 minerals lay there at 3:00.
        self.paid = self.paid or time >= config.TWO_GATES_BASE_FROM and self.bot.minerals >= config.TWO_GATES_BASE_BANK
        return self.paid or time >= (config.TWO_GATES_BASE_AT if self.macro.immortals() else config.TWO_GATES_BASE_LATEST)

    def call_off(self) -> None:
        """Their army comes while our second nexus is being built: 300 of its 400 come back, and we meet them on top of our ramp."""
        bot, army = self.bot, self.bot.army
        begun = [n for n in bot.townhalls.not_ready if n.build_progress < config.TWO_GATES_CALL_OFF_UNTIL]
        if not begun or self.on or not self.above:
            return
        coming, ours = bot.scouting.incoming_army(), army.value(army.units())
        if (coming is None or coming.value < config.TWO_GATES_CALL_OFF * ours
                or ours >= config.TWO_GATES_GO_DOWN * max(bot.scouting.army_estimate(), coming.value)):
            return
        log.info("[%s] an attack from one base is here (%.0f of about %.0f, we have %.0f): second nexus cancelled", bot.time_formatted,
                 coming.value, bot.scouting.army_estimate(), ours)
        self.met = True
        for n in begun:
            n(AbilityId.CANCEL_BUILDINPROGRESS)

    def second_gateway(self) -> bool:
        """It comes right after the first one. The core has to be paid for when that one is done."""
        gates = self.bot.structures(U.GATEWAY)
        if self.macro.count(U.GATEWAY) >= 2 or not gates:
            return False
        left = (1 - max(g.build_progress for g in gates)) * config.GATEWAY_SECONDS
        return self.bot.minerals + config.TWO_GATES_INCOME * left >= 300

    def most_probes(self) -> int:
        """What one base needs, until our second one is nearly finished. Then a few more while they are stronger, but none for a base that the
        army has given up.

        In a practice game all of our probes were in the main from 4:57 on, 32 of them, and eight more followed. Between 4:00 and 6:00 we
        spent 750 on probes and made no stalker at all: a probe is bought from the first 50 minerals, a stalker waits for 125."""
        bot, army = self.bot, self.bot.army
        if self.on or self.above and any(n.build_progress < config.TWO_GATES_PROBES_UNTIL for n in bot.townhalls.not_ready):
            return config.TWO_GATES_PROBES
        if not self.above or army.value(army.units()) >= bot.scouting.army_estimate():
            return config.MAX_WORKERS
        return config.TWO_GATES_PROBES if bot.economy.unsafe_bases else config.TWO_GATES_PROBES_WEAKER

    def sentry_due(self) -> bool:
        """Gas lies there while the minerals go into our second nexus. A sentry takes 100 of it and only 50 minerals, its shield helps on the
        ramp, and its hallucination sees whether they have a second base. In practice games 250 to 420 gas lay unused from 3:45 to 4:30."""
        army, macro, gas = self.bot.army, self.macro, self.bot.vespene
        if not self.above or gas < 100 or not self.bot.structures(U.CYBERNETICSCORE).ready:
            return False
        if macro.saving_for is not U.NEXUS and gas < config.TWO_GATES_SPARE_GAS or macro.immortal_due() is not None and gas < 200:
            return False                # the next immortal comes first
        units = army.units()
        sentries = units.of_type(U.SENTRY).amount + army.pending(U.SENTRY)
        return sentries < config.TWO_GATES_SENTRIES and units.exclude_type(U.SENTRY).amount >= 3 * (sentries + 1)

    def zealots(self) -> int:
        """As many as they have, before we can make anything better. Afterwards stalkers, as long as there is gas."""
        return self.bot.scouting.snapshot().units[U.ZEALOT]

    def who_comes_up(self, known: Units) -> Units:
        """Those of them that our army deals with. It waits on top of the ramp, and whoever stands below is left alone, unless we are clearly
        stronger, or only a few come to our second base when that is finished.

        In a practice game 2,675 of ours went for 1,800 that stood below the cliff of our main. They walked 30 cells around it, got there in
        ones and twos, 2,500 were waiting, and 1,425 of ours died for 725. In two other ones the first few came into sight in front of our
        second base, we went to its entrance, met all of them there, and lost 3,000 of 3,475 and 1,750 of 2,925."""
        bot, army, sc = self.bot, self.bot.army, self.bot.scouting
        ours, here = army.value(army.units()), army.value(known)
        if ours >= config.TWO_GATES_GO_DOWN * max(sc.army_estimate(), here):
            return known
        second = [n for n in bot.townhalls.ready if n.distance_to(bot.start_location) > 5]
        # The others may be right behind them, unless we have just seen them somewhere else.
        if second and here < config.TWO_GATES_FEW * ours and sc.army_located() and sc.army_over_there():
            return known
        top = army.rally_point()
        up = known.filter(lambda e: e.is_flying or e.position.distance_to(top) < config.TWO_GATES_REACH or self._in_main(e.position))
        below = [e.position for e in known if e not in up]
        bot.economy.unsafe_bases |= {n.tag for n in second if any(n.distance_to(p) < config.TWO_GATES_LEFT_ALONE for p in below)
                                     or sc.could_be_at(n.position, config.TWO_GATES_STILL_THERE) >= config.TWO_GATES_FEW * ours}
        return up

    def _in_main(self, p: Point2) -> bool:
        layout = self.bot.layout
        return layout is not None and (int(p.x), int(p.y)) in layout.main

    async def build(self) -> bool:
        """What is bought besides units, pylons and the core."""
        macro, bot = self.macro, self.bot
        if await macro.assimilators():
            return True
        if not bot.structures(U.CYBERNETICSCORE).ready:
            return False
        gates = macro.count(U.GATEWAY)
        building = gates - bot.structures({U.GATEWAY, U.WARPGATE}).ready.amount
        if macro.count(U.ROBOTICSFACILITY) < 1:
            if bot.can_afford(U.ROBOTICSFACILITY):
                return await macro.build_near_pylon(U.ROBOTICSFACILITY)
            macro.saving_for = U.ROBOTICSFACILITY
            return False
        # Two gateways and the robotics facility use up what one base brings in. The little that is left over is for our second base: a third
        # gateway at 2:35 made it come half a minute later, and had nothing to do before that.
        spare = 250 if self.met else 400 + 150
        if not bot.army.waiting_production and bot.minerals >= spare + 150 * building and gates < config.TWO_GATES_AT_MOST:
            return await macro.build_near_pylon(U.GATEWAY)
        return False
