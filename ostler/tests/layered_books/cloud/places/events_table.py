from ostler.words import *
from ..values.region import region

class EventsTable(Place):
    at = At(cloud, "table", product="Amazon DynamoDB", name="events", region=region, key="pk", grows="with use", on_remove="kept")
