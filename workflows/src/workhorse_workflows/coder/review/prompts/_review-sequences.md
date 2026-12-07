## Sequences to walk

The change runs more than once, and its inputs move between runs. A reading of the diff sees each call alone. Walk the sequences where the change meets a second call, a changed input or a value an older release left behind.

First list every site of these four kinds in the diff and the files it touches. Write the list in your reply before you walk any site, and write "none" under a kind with no site.

1. **Overlapping calls.** An async method, handler or callback that awaits and then writes state that another call also writes: a field, a store, a provider, a cache entry, a navigation or a saved record. Each use of a context, ref, widget, component or controller after an await is a site as well.
2. **Derived values kept.** A cached, memoized, keep-alive, singleton or module-level value computed from an input that can change while the process lives: a flag, a session, a user, a tenant, a setting or a permission.
3. **Positions held.** A selection, cursor, focus, expansion or key held in state as an index, or as a copied object, into a list that can reload, filter, sort or arrive late.
4. **Values from before.** A value the previous release stored or sent that the head now reads: a saved session, a cached id, a persisted preference, a stored record, a deep link or a query parameter. Note each comparison or lookup that now expects another form, such as a canonical id where the old release stored an alias.

Then walk each site:

1. Start a second call while the first one waits, and let the first one finish last. Name the state each write leaves. A late write from a superseded call that lands without checking it is still current is a candidate. A use after an await with no check that its owner is still alive is a candidate.
2. Change the input after the value was computed: flip the flag, log out and in as another user, or switch tenant. Name what recomputes the value. When nothing does, the site is a candidate.
3. Reload the list in another order, with the held item gone, and with items added before it. Name the item the held position points at now. A different item, or a reset while the item still exists, is a candidate.
4. Take a value the base release would have stored, and run the head's read of it. A prompt, a reset, a duplicate or a missing item the base never showed is a candidate.

A site that passes its walk stays out of the candidates. Each candidate's `issue` states the sequence that produces it and what the user sees.
