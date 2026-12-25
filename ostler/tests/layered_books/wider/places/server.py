from ostler.words import *
from ..values.card import Card

tracker = Setting(str, sources=("TRACKER_ADDRESS",), starts="https://tracker.example.com")

class Server(Place):
    at = At(call, tracker, product="Acme Tracker"); signed_by = "nobody"; key = Keeps(Card.key, "key"); column = Keeps(Card.column, "column"); sample = "captures/cards.json"
