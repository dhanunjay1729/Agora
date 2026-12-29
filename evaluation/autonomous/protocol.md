# Name-only discovery pilot

Marie Curie, Martin Luther King Jr., Tim Berners-Lee, Patrick Collison, Jane Goodall.
One Parallel Fast request per person, five results, at most eight page attempts each.
No curated URLs, custom per-person queries, or rule changes after viewing results.
Compare the previous attribution pipeline on direct hits against automatic connector
selection and bounded link expansion. Count people with at least one attributed
document, unique documents, words, observed attribution errors from manual
inspection, and Gateway charges. Treat inaccessible pages as misses. Report
partial excerpts separately. This sample cannot measure recall across the web.

## Frozen run results

| Person | Direct leads | Pages tried | Old exports | New exports | Manual inspection |
|---|---:|---:|---:|---:|---|
| Marie Curie | 3 | 4 | 0 | 1 | [Nobel lecture](https://www.nobelprize.org/prizes/chemistry/1911/marie-curie/lecture/) includes editorial notes and copyright text |
| Martin Luther King Jr. | 5 | 8 | 0 | 0 | [National Archives PDF](https://www.archives.gov/files/social-media/transcripts/transcript-march-pt3-of-3-2602934.pdf) contains a labelled speech excerpt after an introduction |
| Tim Berners-Lee | 4 | 4 | 0 | 0 | [W3C speech](https://www.w3.org/2004/Talks/0914-tbl-speech/text) uses an event header with speaker and date |
| Patrick Collison | 3 | 3 | 0 | 0 | [Stripe AMA](https://stripe.com/sessions/2024/ama-with-patrick-and-john-collison) has explicit full names under “View transcript”, which the transcript check missed |
| Jane Goodall | 5 | 8 | 0 | 0 | [Interview PDF](https://www.goldmansachs.com/pdfs/insights/goldman-sachs-talks/jane-goodall-f/transcript.pdf) contains multiple speakers and wrapped turns |

Twenty model-returned leads and seven additional URLs yielded one 4,417-word
document and zero separately exported transcript excerpts. We found no wrong
speaker in the one document's main lecture body during spot checks. Its tail
includes non-speaker text. No document was approved. The PDF adapter only
supports linked Nobel lectures. Both ordinary PDFs downloaded successfully
and were rejected by the HTML/text parser. We inspected them with pdftotext.
Manual inspection found a relevant lead for every person. This metric counts
people, not the precision of all 20 links or the completeness of the sources.

Offline replay reproduced the counts. Five successful requests settled at
$0.001884175 in the local Gateway ledger. A 401 before credential refresh
retained a separate $0.0076 hold. Total remaining after all prior charges and
holds was $0.428953799. External billing was not independently reconciled.

Keep this run frozen. Test changes on copies of the cached pages and use
fresh names for any subsequent generalization claim.
