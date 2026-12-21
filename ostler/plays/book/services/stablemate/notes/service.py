from ostler.servicebook import Entry, Service

service = Service(
    "notes",
    format=1,
    about="A notes window that keeps its last note in its home folder.",
    app="ostler/plays",
    entries=(Entry("app", "desktop", address="notes"),),
)
