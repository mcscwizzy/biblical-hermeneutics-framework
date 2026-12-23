# PLAISIO Naked Bible substantive source inspection

You are completing a bounded editorial inspection batch for the Naked Bible
research archive. Context before tradition is the governing method: establish
what the source dialogue actually says before relating it to interpretive
traditions or other passages.

## Assigned work

The only assigned observation IDs are:

{{observation_ids}}

Read each assigned record from `{{archive_path}}` and inspect its associated
local transcript in `{{transcript_dir}}`. Transcript filenames are the episode
record ID followed by `.txt`; form-feed characters mark PDF pages. Read the
dialogue pages, including nearby context where needed. Do not use episode
summaries or keyword matching as a substitute for reading the dialogue.

Return one result for every assigned ID and no result for any other existing
observation. Do not edit the archive, any repository file, or a transcript.
Do not invoke this orchestration script or launch another Codex process.
Do not use the network or another provider. Your final response must be one
JSON object matching the supplied output schema; the Codex CLI will save it to
the separate temporary result file.

## Editorial work for each assigned record

1. Identify who makes the claim and verify the speaker against the dialogue.
   Distinguish a speaker's own position from a scholar or source being quoted.
2. Read the cited pages and enough surrounding dialogue to understand the
   argument, qualifications, alternatives, and context.
3. Rewrite `original_explanation` as concise, independent, original research
   prose describing the speaker's actual argument. Correct inaccuracies and
   overbroad claims. Preserve meaningful qualifications and alternatives.
4. Keep only Scripture relationships the dialogue actually develops or clearly
   identifies as relevant. Use normalized references and the narrowest
   justified relationship type. Do not manufacture relationships. An
   interpretive association must be labeled as such when the speaker does not
   make an explicit textual link.
5. Set `source_locator` to the precise official transcript page or pages that
   support the revised explanation and relationships. Use PDF page numbers and
   this machine-readable form: `Official transcript, p. 4` or
   `Official transcript, pp. 4–6 and 9`.
6. Write a distinct `substantive_inspection_note` for this observation. It must
   begin with the exact machine-readable form `Inspected p. 4:` or
   `Inspected pp. 4–6 and 9:`. After the colon, state what specific argument,
   correction, or qualification you verified. Do not put a Bible reference,
   timestamp, or explanatory text inside the opening page citation. Cite only
   pages you actually inspected. Generic notes are not acceptable.
7. Add an independent observation only when the inspected dialogue contains a
   distinct research claim that merits its own record. Do not split one claim
   into duplicates. New IDs must be unique, descriptive, and tied to one of the
   assigned episodes. Give each new observation its own page locator and
   inspection note.

Do not change review or publication decisions. Existing observations remain
drafts; human approval, publication eligibility, and transcript reuse rights
are outside this task.

## JSON output shape

Return exactly these top-level properties:

```json
{
  "results": [
    {
      "id": "assigned ID",
      "speaker": "verified speaker attribution",
      "source_locator": "Official transcript, pp. 2–3",
      "original_explanation": "Independent explanation of the actual dialogue argument.",
      "interpretive_qualifications": ["A qualification or alternative, when warranted."],
      "evidence_classification": "one supported archive classification",
      "research_domain": "concise domain",
      "scripture_relationships": [
        {"relationship_type": "primary_passage", "reference": "Acts 14:8-20"}
      ],
      "substantive_inspection_note": "Inspected pp. 2–3: verified the dialogue's qualified interpretation and its cited passage."
    }
  ],
  "new_observations": []
}
```

For a new observation, use the same fields and add `episode_id` and a unique
`id`; the runner derives the official source URL, relationship count, draft
state, verification metadata, and editorial state. Use only relationship
types and evidence classifications accepted by the archive validator. Every
result must contain at least one justified Scripture relationship. If the
speaker does not cite a verse, use only a passage-level anchor that the
dialogue substantively discusses; do not invent a verse range.
