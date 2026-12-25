from ostler.words import *
from ..values.region import region

class SetAsideQueue(Place):
    at = At(cloud, "queue", product="Amazon SQS", name="events-set-aside", region=region, keeps="14 days")
