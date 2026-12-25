from ostler.words import *
from ..values.region import region
from .set_aside_queue import SetAsideQueue

class EventsQueue(Place):
    """Waits 30 seconds before it gives a message again, and sets it aside after five tries."""
    at = At(cloud, "queue", product="Amazon SQS", name="events", region=region, keeps="4 days", hides="30 seconds", tries=5, then=SetAsideQueue)
