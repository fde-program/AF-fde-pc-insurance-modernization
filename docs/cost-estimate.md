# What Friday's demo will cost

For Dana Whitfield. This answers question 2 in our plan for Friday's demo.

**Update, 9 December 2026:** this week's demo uses Amazon Nova Lite through AWS Bedrock instead of
Claude Opus 5.5. Nova Lite costs much less per token, so the figures below are an upper bound. The
$20 daily cap and the $50 hard stop stay the same.

**In short:** we expect the AI service to cost about **$20 in total** for the demo, and we'll stop
it at **$50** whatever happens. We suggest a **daily cap of $20**. Nothing is spent until you
agree, and if your answer to question 1 is no, nothing is spent at all. If a day's cap is reached,
the AI switches off until the next day and supervisors see the full evidence notes with the "AI
summary unavailable" message (T5).

**Which AI:** Claude Opus 5.5, from Anthropic. It's charged by how much text it reads and writes,
counted in tokens (a token is about three-quarters of a word): $4 per million tokens read and $20
per million written. These are Anthropic's list prices as of November 2026; we'll check them again
before anything is spent.

**What one use costs.** We assume each made-up claim has 8 to 12 notes of up to about 150 words.
What the AI writes includes its working-out, which is billed even though you don't see it.

| One use | Reads | Writes | Cost |
| --- | --- | --- | --- |
| A claim summary (the notes, the coverage and our instructions) | about 3,500 tokens | about 1,500 tokens | about 4 cents |
| A question and its answer | about 3,500 tokens | about 1,000 tokens | about 3 cents |

**How many uses, Wednesday to Friday**

| What | Uses | Cost |
| --- | --- | --- |
| Building it and checking the wording | about 200 | about $8 |
| Two full rehearsals on all ten made-up claims | about 220 | about $8 |
| Thursday's reading-time check (five summaries, run twice to be safe) | 10 | under $1 |
| The demo itself (about 10 summaries and 40 of your questions) | about 50 | about $2 |
| **Total** | **about 480** | **about $18, so roughly $20** |

The evidence search runs on the desk's own machine and costs nothing. Our automated tests never
call the AI (T8), so they cost nothing either.

**Why the cap is set where it is:** our busiest day should cost about $10, so a $20 daily cap
leaves room without letting a mistake run up a bill. The $50 stop for the whole demo covers our
estimate being out by more than double.

**Your call:** a smaller model, Claude Sonnet 5.5, would cost about half as much. We'd still
recommend Opus 5.5 for the demo, so you're judging the AI at its best, but it's your choice.
