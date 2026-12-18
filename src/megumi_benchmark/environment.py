"""A single external decision maker over the same session as interactive play."""

from megumi.policies import HumanSeat, ScriptSeat
from megumi.runtime.session import Session
from megumi import World


class Environment:
    def __init__(self, world_id, role, *, settings=None, overrides=None, seats=None, evaluate=True):
        compiled = World.load(world_id, settings=settings, overrides=overrides)
        self.world_id = compiled.id
        self.world, self.bindings = compiled.rules, compiled.bindings
        self.ops, self.digest = compiled.interventions, compiled.config_hash
        if set(seats or {}).difference(self.world.actors):
            raise ValueError("unknown seat")
        self.evaluate = evaluate
        if not evaluate:
            self.bindings = self.bindings.replace(objective=None, preference=None)
        self.actor = tuple(self.world.actors).index(role)
        self.seats = {i: (seats or {}).get(name, ScriptSeat())
                      for i,name in enumerate(self.world.actors)}
        self.seats[self.actor] = HumanSeat()
        self.game = None
        self.menu = ()

    def _drive(self, **kwargs):
        obs = {}
        self.menu = ()
        for event in self.game.events(auto=True, **kwargs):
            if event['event']=='waiting':
                obs = event['info']
                if 'plan_space' in event:
                    from megumi.kernel.plans import PlanSpace
                    self.menu=PlanSpace.restore(event['plan_space'])
                else:
                    self.menu = tuple(map(tuple,event['legal']))
        return obs, {'legal_actions':self.menu, 'state':self.game.state,
                     'resources':self.bindings.meta['resource_names']}

    def reset(self, seed=20261215):
        self.close()
        self.game = Session(self.bindings,self.seats,seed,self.ops)
        return self._drive()

    def step(self, action, *, beliefs=None, utterance=None):
        ids = (action,) if isinstance(action,str) else tuple(action)
        if ids not in self.menu:
            raise ValueError('action outside legal menu')
        obs, info = self._drive(actions={self.actor:ids}, beliefs={self.actor:beliefs or {}},
                                texts={self.actor:utterance} if utterance else {})
        done = self.game.state=='FINISHED'
        history = self.game.line.history
        measure = self.bindings.objective
        objective = tuple(measure(history,self.actor)) if measure is not None else ()
        if done and self.evaluate:
            info['private_payoff'] = self.game.private_payoff(self.actor,history)
        return obs, objective if done else (0.,)*len(objective), done, False, info

    def legal_actions(self):
        return self.menu

    def next_actions(self, picks=()):
        if hasattr(self.menu,'extend'):
            return self.menu.extend(picks)
        from collections import Counter
        return tuple(a for a in self.bindings.actions
                     if any(Counter((*picks,a))<=Counter(row) for row in self.menu))

    def action_mask(self):
        return {a:(a,) in self.menu for a in self.bindings.actions}

    def replay(self):
        if not self.game or self.game.state!='FINISHED':
            raise ValueError('complete episode before exporting')
        return self.game.report(self.world_id,self.digest)['bundle']

    def close(self):
        if self.game:
            self.game.control('abort')
        self.game = None
        self.menu = ()


def make(world_id, role, **kwargs):
    return Environment(world_id,role,**kwargs)
