"""A timed Overcooked match driven by the two Jason chefs."""

from uuid import uuid4

from overcooked_ai_py.mdp.actions import Action, Direction
from overcooked_ai_py.mdp.overcooked_mdp import OvercookedGridworld, Recipe


ACTIONS = {
    "north": Direction.NORTH,
    "south": Direction.SOUTH,
    "east": Direction.EAST,
    "west": Direction.WEST,
    "interact": Action.INTERACT,
    "stay": Action.STAY,
}


class Match:
    def __init__(self, layout, duration, ticks_per_second, owner, team):
        self.id = uuid4().hex
        self.owner = owner
        self.team = team
        self.layout = layout
        self.duration = duration
        self.ticks_per_second = ticks_per_second
        self.mdp = OvercookedGridworld.from_layout_name(layout)
        self.state = self.mdp.get_standard_start_state()
        if len(self.state.players) != 2:
            raise ValueError("A match needs a layout with exactly two chefs.")
        self.final_tick = self.state.timestep + duration * ticks_per_second
        self.score = 0
        self.pending = {}
        self.last_actions = []
        self.reward_by_chef = [0, 0]

    def queue_action(self, tick, chef, action):
        # At most one decision per chef for the state that was actually seen.
        if (type(tick) is not int or tick != self.state.timestep or
                type(chef) is not int or chef not in (0, 1) or
                chef in self.pending or not isinstance(action, str) or action not in ACTIONS):
            return False
        self.pending[chef] = action
        return True

    def step(self):
        self.last_actions = [self.pending.get(chef, "stay") for chef in (0, 1)]
        self.pending.clear()
        joint_action = [ACTIONS[action] for action in self.last_actions]
        self.state, info = self.mdp.get_state_transition(self.state, joint_action)
        self.reward_by_chef = info["sparse_reward_by_agent"]
        self.score += sum(self.reward_by_chef)

    @property
    def finished(self):
        return self.state.timestep >= self.final_tick

    def snapshot(self):
        return {
            "match_id": self.id,
            "tick": self.state.timestep,
            "time_left": (self.final_tick - self.state.timestep) / self.ticks_per_second,
            "score": self.score,
            "state": self.state.to_dict(),
            "last_actions": self.last_actions,
            "reward_by_chef": self.reward_by_chef,
        }

    def start_info(self):
        recipes = sorted(Recipe.ALL_RECIPES, key=lambda recipe: recipe.ingredients)
        return {
            "match_id": self.id,
            "layout": self.layout,
            "terrain": self.mdp.terrain_mtx,
            "duration": self.duration,
            "rules": {
                "max_ingredients": Recipe.MAX_NUM_INGREDIENTS,
                "order_bonus": self.mdp.order_bonus,
                "auto_cook": self.mdp.old_dynamics,
                "recipes": [
                    {"ingredients": recipe.ingredients, "cook_ticks": recipe.time, "value": recipe.value}
                    for recipe in recipes
                ],
            },
            "snapshot": self.snapshot(),
        }
