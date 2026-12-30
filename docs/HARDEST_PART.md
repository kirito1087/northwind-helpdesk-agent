# What was the hardest part, and what would I improve with more time?

**The hardest part was making the agent stop talking when it had nothing to say.**

Retrieval always returns something. Ask a handbook that covers casual leave about
parental leave and the search hands back the casual leave section, because the
words "leave" and "policy" are right there. My first version answered that
question confidently, with a citation, and it was wrong. A wrong answer with a
citation is worse than no answer, because the citation makes it look checked.

So I added a relevance gate: if the best passage scores low, or the passages use
few of the question's content words, the agent says it could not find the answer
and points at a person. Then I had the opposite problem. "My VPN keeps dropping
every ten minutes" got refused, because "keeps" and "ten" appear nowhere in the
handbook. That is how I learned that the gate is not a threshold you tune once.
It is a decision about which words count, so I moved tokenising and stemming into
one shared module, added light verbs and spelled-out numbers to the stop list, and
wrote twenty answerable and twelve off-topic questions to check the gate against.
Ten of them live in `tests/test_rag.py`, five answerable and five off-topic, so the
gate cannot drift without a test going red.

The second half of the same problem is the numbers. An answer can be retrieved
correctly and still state the wrong figure, so every number in the answer has to
appear in the passage it cites. That check is the reason I trust the thing enough
to demo it.

With more time I would: replace the hashing embedder with a small local sentence
model so the gate stops depending on word overlap, and make ticket status a
follow-up intent, since right now the agent can raise a ticket but cannot tell you
what happened to it.

Running the Postgres backend in CI used to be on that list. It is not any more:
the `postgres` job in `.github/workflows/ci.yml` loads the schema and the seed data
into a Postgres 16 service container and runs `tests/test_postgres.py` against it
on every push, so the backend is exercised and not just written.
