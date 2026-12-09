"""Deterministic Overcooked-AI rules for the two-chef assessment.

The simulation and layouts are adapted from Overcooked-AI and Margarita
Radeva's OvercookedAIGameLogic. See the accompanying MIT license.
"""

import copy
import itertools
import json
from collections import defaultdict
from pathlib import Path

from overcooked_ai_py.mdp.actions import Action, Direction


LAYOUTS_DIR = Path(__file__).resolve().parents[1] / "data" / "layouts"


def read_layout(layout_name):
    """Read a named layout without configuring a running kitchen's recipe rules."""
    if not isinstance(layout_name, str) or not layout_name or not all(
        char.isascii() and (char.isalnum() or char in "_-") for char in layout_name
    ):
        raise ValueError("Invalid layout name")
    with (LAYOUTS_DIR / (layout_name + ".json")).open(encoding="utf-8") as stream:
        return json.load(stream)


class Recipe:
    """Recipes are identified by their sorted ingredients; each match configures their rules."""

    TOMATO = "tomato"
    ONION = "onion"
    ALL_INGREDIENTS = (ONION, TOMATO)
    MAX_NUM_INGREDIENTS = 3

    def __init__(self, ingredients):
        self._ingredients = tuple(sorted(ingredients))
        if not 1 <= len(self._ingredients) <= self.MAX_NUM_INGREDIENTS:
            raise ValueError("Invalid number of ingredients")
        if any(item not in self.ALL_INGREDIENTS for item in self._ingredients):
            raise ValueError("Unknown ingredient")

    @property
    def ingredients(self):
        return self._ingredients

    def __hash__(self):
        return hash(self.ingredients)

    def __eq__(self, other):
        if not isinstance(other, Recipe):
            return NotImplemented
        return self.ingredients == other.ingredients

    def __lt__(self, other):
        # The original menu groups single-ingredient recipes ahead of mixed recipes.
        return self.menu_index < other.menu_index

    @property
    def menu_index(self):
        tomatoes = self.ingredients.count(self.TOMATO)
        onions = self.ingredients.count(self.ONION)
        base = self.MAX_NUM_INGREDIENTS + 1
        index = onions + base * tomatoes
        return index * (1 + base ** 2) if onions and tomatoes else index

    @property
    def value(self):
        return self._values[self.ingredients]

    @property
    def time(self):
        return self._times[self.ingredients]

    def to_dict(self):
        return {"ingredients": self.ingredients}

    @classmethod
    def from_dict(cls, data):
        return cls(data["ingredients"])

    @classmethod
    def configure(cls, conf):
        cls.MAX_NUM_INGREDIENTS = conf.get("max_num_ingredients", 3)
        ingredients = (
            combo
            for length in range(1, cls.MAX_NUM_INGREDIENTS + 1)
            for combo in itertools.combinations_with_replacement(cls.ALL_INGREDIENTS, length)
        )
        cls.ALL_RECIPES = tuple(sorted(cls(combo) for combo in ingredients))

        def lookup(fixed, by_recipe, onion, tomato):
            # A layout may set a fixed value, per-recipe values, or values per ingredient.
            modes = int(fixed in conf) + int(by_recipe in conf) + int(onion in conf or tomato in conf)
            if modes > 1 or (onion in conf) != (tomato in conf):
                raise ValueError(f"Conflicting or incomplete recipe parameters for {fixed}")
            table = {recipe.ingredients: conf.get(fixed, 20) for recipe in cls.ALL_RECIPES}
            if by_recipe in conf:
                orders = conf["all_orders"]
                if not orders or len(orders) != len(conf[by_recipe]):
                    raise ValueError(f"{by_recipe} requires one entry per starting order")
                for order, number in zip(orders, conf[by_recipe]):
                    table[cls.from_dict(order).ingredients] = number
            elif onion in conf:
                for items in table:
                    table[items] = items.count(cls.ONION) * conf[onion] + items.count(cls.TOMATO) * conf[tomato]
            return table

        cls._values = lookup("delivery_reward", "recipe_values", "onion_value", "tomato_value")
        cls._times = lookup("cook_time", "recipe_times", "onion_time", "tomato_time")


class ObjectState:
    """
    State of an object in OvercookedGridworld.
    """

    def __init__(self, name, position, **kwargs):
        """
        name (str): The name of the object
        position (int, int): Tuple for the current location of the object.
        """
        self.name = name
        self._position = tuple(position)

    @property
    def position(self):
        return self._position

    @position.setter
    def position(self, new_pos):
        self._position = new_pos

    def is_valid(self):
        return self.name in ["onion", "tomato", "dish"]

    def deepcopy(self):
        return ObjectState(self.name, self.position)

    def to_dict(self):
        return {"name": self.name, "position": self.position}

    @classmethod
    def from_dict(cls, obj_dict):
        obj_dict = copy.deepcopy(obj_dict)
        return ObjectState(**obj_dict)


class SoupState(ObjectState):
    def __init__(
        self,
        position,
        ingredients=(),
        cooking_tick=-1,
        cook_time=None,
        **kwargs
    ):
        """
        Represents a soup object. An object becomes a soup the instant it is placed in a pot. The
        soup's recipe is a list of ingredient names used to create it. A soup's recipe is undetermined
        until it has begun cooking.

        position (tuple): (x, y) coordinates in the grid
        ingredients (list(ObjectState)): Ingredients placed in this soup.
        cooking (int): How long the soup has been cooking for. -1 means cooking hasn't started yet
        cook_time(int): How long soup needs to be cooked, used only mostly for getting soup from dict with supplied cook_time, if None self.recipe.time is used
        """
        super().__init__("soup", position)
        self._ingredients = list(ingredients)
        self._cooking_tick = cooking_tick
        self._recipe = None
        self._cook_time = cook_time

    @ObjectState.position.setter
    def position(self, new_pos):
        self._position = new_pos
        for ingredient in self._ingredients:
            ingredient.position = new_pos

    @property
    def ingredients(self):
        return [ingredient.name for ingredient in self._ingredients]

    @property
    def is_cooking(self):
        return not self.is_idle and not self.is_ready

    @property
    def recipe(self):
        if self.is_idle:
            raise ValueError(
                "Recipe is not determined until soup begins cooking"
            )
        if not self._recipe:
            self._recipe = Recipe(self.ingredients)
        return self._recipe

    @property
    def value(self):
        return self.recipe.value

    @property
    def cook_time(self):
        # used mostly when cook time is supplied by state dict
        if self._cook_time is not None:
            return self._cook_time
        else:
            return self.recipe.time

    @property
    def cook_time_remaining(self):
        return max(0, self.cook_time - self._cooking_tick)

    @property
    def is_ready(self):
        if self.is_idle:
            return False
        return self._cooking_tick >= self.cook_time

    @property
    def is_idle(self):
        return self._cooking_tick < 0

    @property
    def is_full(self):
        return (
            not self.is_idle
            or len(self.ingredients) == Recipe.MAX_NUM_INGREDIENTS
        )

    def is_valid(self):
        if not all(
            [
                ingredient.position == self.position
                for ingredient in self._ingredients
            ]
        ):
            return False
        if len(self.ingredients) > Recipe.MAX_NUM_INGREDIENTS:
            return False
        return True

    def add_ingredient(self, ingredient):
        if not ingredient.name in Recipe.ALL_INGREDIENTS:
            raise ValueError("Invalid ingredient")
        if self.is_full:
            raise ValueError("Reached maximum number of ingredients in recipe")
        ingredient.position = self.position
        self._ingredients.append(ingredient)

    def begin_cooking(self):
        if not self.is_idle:
            raise ValueError("Cannot begin cooking this soup at this time")
        if len(self.ingredients) == 0:
            raise ValueError(
                "Must add at least one ingredient to soup before you can begin cooking"
            )
        self._cooking_tick = 0

    def cook(self):
        if self.is_idle:
            raise ValueError("Must begin cooking before advancing cook tick")
        if self.is_ready:
            raise ValueError("Cannot cook a soup that is already done")
        self._cooking_tick += 1

    def deepcopy(self):
        return SoupState(
            self.position,
            [ingredient.deepcopy() for ingredient in self._ingredients],
            self._cooking_tick,
            self._cook_time,
        )

    def to_dict(self):
        info_dict = super().to_dict()
        ingredients_dict = [
            ingredient.to_dict() for ingredient in self._ingredients
        ]
        info_dict["_ingredients"] = ingredients_dict
        info_dict["cooking_tick"] = self._cooking_tick
        info_dict["is_cooking"] = self.is_cooking
        info_dict["is_ready"] = self.is_ready
        info_dict["is_idle"] = self.is_idle
        info_dict["cook_time"] = -1 if self.is_idle else self.cook_time

        # The original renderer also reads the tick under this name.
        info_dict["_cooking_tick"] = self._cooking_tick
        return info_dict

    @classmethod
    def from_dict(cls, object_data):
        if object_data["name"] != "soup":
            return ObjectState.from_dict(object_data)
        ingredients = [ObjectState.from_dict(item) for item in object_data["_ingredients"]]
        cook_time = object_data.get("cook_time")
        return cls(
            object_data["position"], ingredients, object_data["cooking_tick"],
            cook_time if cook_time is not None and cook_time >= 0 else None,
        )


class PlayerState:
    """
    State of a player in OvercookedGridworld.

    position: (x, y) tuple representing the player's location.
    orientation: Direction.NORTH/SOUTH/EAST/WEST representing orientation.
    held_object: ObjectState representing the object held by the player, or
                 None if there is no such object.
    """

    def __init__(self, position, orientation, held_object=None):
        self.position = tuple(position)
        self.orientation = tuple(orientation)
        self.held_object = held_object

        assert self.orientation in Direction.ALL_DIRECTIONS
        if self.held_object is not None:
            assert isinstance(self.held_object, ObjectState)
            assert self.held_object.position == self.position

    @property
    def pos_and_or(self):
        return (self.position, self.orientation)

    def has_object(self):
        return self.held_object is not None

    def get_object(self):
        assert self.has_object()
        return self.held_object

    def set_object(self, obj):
        assert not self.has_object()
        obj.position = self.position
        self.held_object = obj

    def remove_object(self):
        assert self.has_object()
        obj = self.held_object
        self.held_object = None
        return obj

    def update_pos_and_or(self, new_position, new_orientation):
        self.position = new_position
        self.orientation = new_orientation
        if self.has_object():
            self.get_object().position = new_position

    def deepcopy(self):
        new_obj = (
            None if self.held_object is None else self.held_object.deepcopy()
        )
        return PlayerState(self.position, self.orientation, new_obj)

    def to_dict(self):
        return {
            "position": self.position,
            "orientation": self.orientation,
            "held_object": self.held_object.to_dict()
            if self.held_object is not None
            else None,
        }

    @staticmethod
    def from_dict(player_dict):
        player_dict = copy.deepcopy(player_dict)
        held_obj = player_dict.get("held_object", None)
        if held_obj is not None:
            player_dict["held_object"] = SoupState.from_dict(held_obj)
        return PlayerState(**player_dict)


class OvercookedState:
    """A state in OvercookedGridworld."""

    def __init__(
        self,
        players,
        objects,
        bonus_orders=(),
        all_orders=(),
        timestep=0,
        **kwargs
    ):
        """
        players (list(PlayerState)): Currently active PlayerStates (index corresponds to number)
        objects (dict({tuple:list(ObjectState)})):  Dictionary mapping positions (x, y) to ObjectStates.
            NOTE: Does NOT include objects held by players (they are in
            the PlayerState objects).
        bonus_orders (list(dict)):   Current orders worth a bonus
        all_orders (list(dict)):     Current orders allowed at all
        timestep (int):  The current timestep of the state

        """
        bonus_orders = [Recipe.from_dict(order) for order in bonus_orders]
        all_orders = [Recipe.from_dict(order) for order in all_orders]
        for pos, obj in objects.items():
            assert obj.position == pos
        self.players = tuple(players)
        self.objects = objects
        self._bonus_orders = bonus_orders
        self._all_orders = all_orders
        self.timestep = timestep

        assert set(self.bonus_orders).issubset(
            set(self.all_orders)
        ), "Bonus orders must be a subset of all orders"

    @property
    def player_positions(self):
        return tuple(player.position for player in self.players)

    @property
    def player_orientations(self):
        return tuple(player.orientation for player in self.players)

    @property
    def all_orders(self):
        return sorted(self._all_orders)

    @property
    def bonus_orders(self):
        return sorted(self._bonus_orders)

    def has_object(self, pos):
        return pos in self.objects

    def get_object(self, pos):
        assert self.has_object(pos)
        return self.objects[pos]

    def add_object(self, obj, pos=None):
        if pos is None:
            pos = obj.position

        assert not self.has_object(pos)
        obj.position = pos
        self.objects[pos] = obj

    def remove_object(self, pos):
        assert self.has_object(pos)
        obj = self.objects[pos]
        del self.objects[pos]
        return obj

    @classmethod
    def from_players_pos_and_or(
        cls, players_pos_and_or, bonus_orders=(), all_orders=()
    ):
        """
        Make a dummy OvercookedState with no objects based on the passed in player
        positions and orientations and order list
        """
        return cls(
            [
                PlayerState(*player_pos_and_or)
                for player_pos_and_or in players_pos_and_or
            ],
            objects={},
            bonus_orders=bonus_orders,
            all_orders=all_orders,
        )

    @classmethod
    def from_player_positions(
        cls, player_positions, bonus_orders=(), all_orders=()
    ):
        """
        Make a dummy OvercookedState with no objects and with players facing
        North based on the passed in player positions and order list
        """
        dummy_pos_and_or = [(pos, Direction.NORTH) for pos in player_positions]
        return cls.from_players_pos_and_or(
            dummy_pos_and_or, bonus_orders, all_orders
        )

    def deepcopy(self):
        state = copy.copy(self)
        state.players = tuple(player.deepcopy() for player in self.players)
        state.objects = {pos: obj.deepcopy() for pos, obj in self.objects.items()}
        # Recipes are immutable. Only the lists change when a delivery is made.
        state._all_orders = self._all_orders.copy()
        state._bonus_orders = self._bonus_orders.copy()
        return state

    def to_dict(self):
        return {
            "players": [p.to_dict() for p in self.players],
            "objects": [obj.to_dict() for obj in self.objects.values()],
            "bonus_orders": [order.to_dict() for order in self.bonus_orders],
            "all_orders": [order.to_dict() for order in self.all_orders],
            "timestep": self.timestep,
        }

    @staticmethod
    def from_dict(state_dict):
        state_dict = copy.deepcopy(state_dict)
        state_dict["players"] = [
            PlayerState.from_dict(p) for p in state_dict["players"]
        ]
        object_list = [SoupState.from_dict(o) for o in state_dict["objects"]]
        state_dict["objects"] = {ob.position: ob for ob in object_list}
        return OvercookedState(**state_dict)


class OvercookedGridworld:
    """Kitchen geometry, recipe configuration and deterministic game rules."""

    DISPENSERS = {"O": "onion", "T": "tomato", "D": "dish"}

    def __init__(
        self,
        terrain,
        start_player_positions,
        start_bonus_orders=(),
        layout_name="unnamed_layout",
        start_all_orders=(),
        num_items_for_soup=3,
        order_bonus=2,
        start_state=None,
        old_dynamics=False,
        **kwargs
    ):
        """
        terrain: a matrix of strings that encode the MDP layout
        layout_name: string identifier of the layout
        start_player_positions: tuple of positions for both players' starting positions
        start_bonus_orders: List of recipes dicts that are worth a bonus
        all_orders: List of all available order dicts the players can make, defaults to one order per possible recipe when omitted
        num_items_for_soup: Maximum number of ingredients that can be placed in a soup
        order_bonus: Multiplicative factor for serving a bonus recipe
        start_state: Default start state returned by get_standard_start_state
        """
        self._configure_recipes(start_all_orders, num_items_for_soup, **kwargs)
        self.start_all_orders = (
            [r.to_dict() for r in Recipe.ALL_RECIPES]
            if not start_all_orders
            else start_all_orders
        )
        if old_dynamics:
            assert all(
                [
                    len(order["ingredients"]) == 3
                    for order in self.start_all_orders
                ]
            ), "Only accept orders with 3 items when using the old_dynamics"
        self.height = len(terrain)
        self.width = len(terrain[0])
        self.shape = (self.width, self.height)
        self.terrain_mtx = terrain
        self.terrain_pos_dict = self._get_terrain_type_pos_dict()
        self.start_player_positions = start_player_positions
        self.num_players = len(start_player_positions)
        self.start_bonus_orders = start_bonus_orders
        self.layout_name = layout_name
        self.order_bonus = order_bonus
        self.start_state = OvercookedState.from_dict(start_state) if start_state else None
        # determines whether to start cooking automatically once 3 items are in the pot
        self.old_dynamics = old_dynamics

    @staticmethod
    def from_layout_name(layout_name, **overrides):
        """Load a named JSON kitchen from the bundled layout directory."""
        params = read_layout(layout_name)
        grid = params.pop("grid")
        params.update(overrides)
        params["layout_name"] = layout_name
        return OvercookedGridworld.from_grid(grid, params)

    @staticmethod
    def parse_grid(grid):
        terrain = [list(row) for row in grid]
        OvercookedGridworld._assert_valid_grid(terrain)
        starts = [None, None]
        for y, row in enumerate(terrain):
            for x, cell in enumerate(row):
                if cell in ("1", "2"):
                    starts[int(cell) - 1] = (x, y)
                    row[x] = " "
        return terrain, starts

    @staticmethod
    def from_grid(grid, params=None):
        terrain, starts = OvercookedGridworld.parse_grid(grid)
        return OvercookedGridworld(terrain, starts, **(params or {}))

    @staticmethod
    def layout_preview(layout_name):
        params = read_layout(layout_name)
        terrain, starts = OvercookedGridworld.parse_grid(params["grid"])
        state = params.get("start_state") or OvercookedState.from_player_positions(starts).to_dict()
        return {"terrain": terrain, "state": {"players": state["players"], "objects": state["objects"]}}

    def _configure_recipes(
        self, start_all_orders, num_items_for_soup, **kwargs
    ):
        self.recipe_config = {
            "max_num_ingredients": num_items_for_soup,
            "all_orders": start_all_orders,
            **kwargs,
        }
        Recipe.configure(self.recipe_config)

    def get_standard_start_state(self):
        if self.start_state:
            return self.start_state.deepcopy()
        start_state = OvercookedState.from_player_positions(
            self.start_player_positions,
            bonus_orders=self.start_bonus_orders,
            all_orders=self.start_all_orders,
        )
        return start_state

    def get_state_transition(self, state, joint_action):
        """Resolve simultaneous actions and return the new state and delivery points."""
        if len(joint_action) != self.num_players or any(
            action not in Action.ALL_ACTIONS for action in joint_action
        ):
            raise ValueError("Supply one legal action for each chef")
        new_state = state.deepcopy()
        points = self.resolve_interacts(new_state, joint_action)
        self.resolve_movement(new_state, joint_action)
        self.step_environment_effects(new_state)
        return new_state, {"sparse_reward_by_agent": points}

    def resolve_interacts(self, state, joint_action):
        """Resolve interactions in chef order, before either chef moves."""
        points = [0] * self.num_players
        for index, (player, action) in enumerate(zip(state.players, joint_action)):
            if action != Action.INTERACT:
                continue
            target = Action.move_in_direction(player.position, player.orientation)
            terrain = self.get_terrain_type_at_pos(target)
            held = player.held_object

            if terrain == "X":
                if held is not None and not state.has_object(target):
                    state.add_object(player.remove_object(), target)
                elif held is None and state.has_object(target):
                    player.set_object(state.remove_object(target))
            elif terrain in self.DISPENSERS and held is None:
                player.set_object(ObjectState(self.DISPENSERS[terrain], player.position))
            elif terrain == "P":
                if held is None:
                    if not self.old_dynamics and self.soup_to_be_cooked_at_location(state, target):
                        state.get_object(target).begin_cooking()
                elif held.name == "dish" and self.soup_ready_at_location(state, target):
                    player.remove_object()
                    player.set_object(state.remove_object(target))
                elif held.name in Recipe.ALL_INGREDIENTS:
                    if not state.has_object(target):
                        state.add_object(SoupState(target, ingredients=[]))
                    soup = state.get_object(target)
                    if not soup.is_full:
                        soup.add_ingredient(player.remove_object())
            elif terrain == "S" and held is not None and held.name == "soup":
                points[index] = self.deliver_soup(state, player, held)
        return points

    def get_recipe_value(self, state, recipe):
        if recipe not in state.all_orders:
            return 0
        if recipe in state.bonus_orders:
            return self.order_bonus * recipe.value
        return recipe.value

    def deliver_soup(self, state, player, soup):
        """Consume the soup and one matching order, including any bonus."""
        player.remove_object()
        if not soup.is_ready or soup.recipe not in state.all_orders:
            return 0
        points = self.get_recipe_value(state, soup.recipe)
        state._all_orders.remove(soup.recipe)
        if soup.recipe in state._bonus_orders:
            state._bonus_orders.remove(soup.recipe)
        return points

    def resolve_movement(self, state, joint_action):
        """Resolve player movement and deal with possible collisions"""
        (
            new_positions,
            new_orientations,
        ) = self.compute_new_positions_and_orientations(
            state.players, joint_action
        )
        for player_state, new_pos, new_o in zip(
            state.players, new_positions, new_orientations
        ):
            player_state.update_pos_and_or(new_pos, new_o)

    def compute_new_positions_and_orientations(
        self, old_player_states, joint_action
    ):
        """Compute new positions and orientations ignoring collisions"""
        new_positions, new_orientations = list(
            zip(
                *[
                    self._move_if_direction(p.position, p.orientation, a)
                    for p, a in zip(old_player_states, joint_action)
                ]
            )
        )
        old_positions = tuple(p.position for p in old_player_states)
        new_positions = self._handle_collisions(old_positions, new_positions)
        return new_positions, new_orientations

    def is_transition_collision(self, old_positions, new_positions):
        # Checking for any players ending in same square
        if self.is_joint_position_collision(new_positions):
            return True
        # Check if any two players crossed paths
        for idx0, idx1 in itertools.combinations(range(self.num_players), 2):
            p1_old, p2_old = old_positions[idx0], old_positions[idx1]
            p1_new, p2_new = new_positions[idx0], new_positions[idx1]
            if p1_new == p2_old and p1_old == p2_new:
                return True
        return False

    def is_joint_position_collision(self, joint_position):
        return any(
            pos0 == pos1
            for pos0, pos1 in itertools.combinations(joint_position, 2)
        )

    def step_environment_effects(self, state):
        state.timestep += 1
        for obj in state.objects.values():
            if obj.name == "soup":
                # automatically starts cooking when the pot has 3 ingredients
                if self.old_dynamics and (
                    not obj.is_cooking
                    and not obj.is_ready
                    and len(obj.ingredients) == 3
                ):
                    obj.begin_cooking()
                if obj.is_cooking:
                    obj.cook()

    def _handle_collisions(self, old_positions, new_positions):
        """If agents collide, they stay at their old locations"""
        if self.is_transition_collision(old_positions, new_positions):
            return old_positions
        return new_positions

    def _get_terrain_type_pos_dict(self):
        pos_dict = defaultdict(list)
        for y, terrain_row in enumerate(self.terrain_mtx):
            for x, terrain_type in enumerate(terrain_row):
                pos_dict[terrain_type].append((x, y))
        return pos_dict

    def _move_if_direction(self, position, orientation, action):
        """Returns position and orientation that would
        be obtained after executing action"""
        if action not in Action.MOTION_ACTIONS:
            return position, orientation
        new_pos = Action.move_in_direction(position, action)
        new_orientation = orientation if action == Action.STAY else action
        if new_pos not in self.get_valid_player_positions():
            return position, new_orientation
        return new_pos, new_orientation

    def get_valid_player_positions(self):
        return self.terrain_pos_dict[" "]

    def get_terrain_type_at_pos(self, pos):
        x, y = pos
        return self.terrain_mtx[y][x]

    def soup_ready_at_location(self, state, pos):
        if not state.has_object(pos):
            return False
        obj = state.get_object(pos)
        assert obj.name == "soup", "Object in pot was not soup"
        return obj.is_ready

    def soup_to_be_cooked_at_location(self, state, pos):
        if not state.has_object(pos):
            return False
        obj = state.get_object(pos)
        return (
            obj.name == "soup"
            and not obj.is_cooking
            and not obj.is_ready
            and len(obj.ingredients) > 0
        )

    @staticmethod
    def _assert_valid_grid(grid):
        """Check that the two chefs can start on a bounded kitchen grid."""
        if not grid or not grid[0] or any(len(row) != len(grid[0]) for row in grid):
            raise ValueError("The kitchen grid must be a nonempty rectangle")
        cells = [cell for row in grid for cell in row]
        if any(cell not in "XOPDST12 " for cell in cells):
            raise ValueError("Unknown kitchen tile")
        border = grid[0] + grid[-1] + [row[0] for row in grid] + [row[-1] for row in grid]
        if any(cell not in "XOPDST" for cell in border):
            raise ValueError("The boundary must consist of counters or kitchen stations")
        if cells.count("1") != 1 or cells.count("2") != 1:
            raise ValueError("Provide one starting position for each chef (1 and 2)")
        if not {"D", "S", "P"}.issubset(cells) or not {"O", "T"}.intersection(cells):
            raise ValueError("Provide a dish dispenser, serving point, pot and ingredient supply")
