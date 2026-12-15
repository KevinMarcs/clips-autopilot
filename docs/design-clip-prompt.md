# Design notes

## Structure
The prompt moves from the viewer to the machine. It opens with who the viewer is (a stranger, mid-scroll), because every later rule is a consequence of that. Then come the hard shape rules (length, count, exact boundaries), then rejections, then taxonomy (pillar, hook type, score), then text fields, a short workflow, and last the output schema. Hard constraints sit before taste so the model never trades a rule for charm. The schema comes last so it is the freshest thing in context when the model starts writing.

Rules that the surrounding code enforces are stated with their reasons (e.g. why a mid-sentence start fails), because a model that understands the reason avoids the whole family of failures, not just the quoted examples. Empty output is explicitly allowed, to remove pressure to pad.

## Hook types
Six values: claim, question, story, number, warning, confession. They are split by what the first sentence does to the viewer, not by topic: assert, ask, narrate, quantify, caution, admit. Each is a different reason to stay past two seconds, so they are distinct enough to classify reliably, and few enough that the model rarely hesitates. The tie-break rule (pick the type doing the most work in the first three seconds) keeps labels consistent across parts.

## Rubric
Five levels anchored on one question: would a stranger stay, finish and share? 5 is rare by design (at most one per part) so the code can cap and rank with real signal. 1 and 2 are defined but discouraged, since the code prefers fewer clips over weak ones. A one-point penalty for dragging middles or weak endings pushes the model to judge the whole clip, not just the opening line. Output is ordered best to worst to make ranking robust even if scores tie.
