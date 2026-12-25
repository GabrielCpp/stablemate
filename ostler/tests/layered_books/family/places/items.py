from ostler.words import *
from ..values.item import Item
from ..rules.folded import folded

class Items(Place):
    at = At(store)
    id = Keeps(Item.id, unique=True)
    name = Keeps(Item.name)
    folded = Keeps(Item.folded, unique=True)
    bought = Keeps(Item.bought)
