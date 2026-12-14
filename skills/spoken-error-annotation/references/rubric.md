# Annotation rubric (public, generic)

This rubric is organized around three objective tests. An item is reported only if
it passes all three; nothing here depends on a private category priority list.

## Test 1 — Can a machine verify it?

The error must be a form-level problem that can be checked without judging style,
tone, accent or intent. Acceptable families:

- verb form and tense consistency
- subject–verb agreement
- article / determiner presence
- preposition and collocation
- word form (e.g. comparative / plural)
- word order that changes meaning

Reject: pronunciation, intonation, stress, fluency opinions, "sounds unnatural",
content or logic criticism, and anything that requires hearing the audio.

## Test 2 — Can the evidence be located in the transcript?

`evidence` must be copied verbatim from the transcript. It may differ only in
case, whitespace, apostrophes and punctuation. If you cannot point at the exact
words, do not report the item.

Also reject transcription noise:

- filler tokens (`um`, `uh`, `erm`) and discourse fillers (`you know`, `I mean`)
- truncated words at segment boundaries
- obvious ASR substitutions that produce a non-word
- a "correction" that differs from the evidence only by punctuation or casing

## Test 3 — Can a concrete rewrite be produced?

`suggestion` must be the corrected form of the same fragment, not a description
and not a full-sentence rewrite. The pair must differ in more than formatting:
`"discuss about"` → `"discuss"` is valid; `"Discuss about"` → `"discuss about"`
is not.

## Output contract

```json
{
  "items": [
    {
      "type": "grammar | word",
      "subtype": "short free-form label",
      "evidence": "verbatim fragment",
      "suggestion": "corrected fragment",
      "confidence": 0.0
    }
  ],
  "metrics": {"words": 0, "wpm": 0}
}
```

## Limits (configurable by the caller)

- `min_words`: skip transcripts shorter than this; short fragments produce noise.
- `min_confidence`: drop low-certainty items.
- `max_items`: total cap per transcript.
- `max_per_type`: cap per error family, so one repeated mistake cannot fill the list.

Values in `scripts/annotate.py` are example defaults for this repository; callers
should set their own.
