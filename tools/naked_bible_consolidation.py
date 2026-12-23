"""5C.10. Run as a module. No network, transcript bodies or runtime imports."""

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
import re
import unicodedata

from tools import naked_bible_research as nb
from tools import naked_bible_verification as verification
from tools.naked_bible_reconciliation import ARCHIVE, ROOT, AUDIT, DECISIONS, records

OUT = AUDIT / "consolidation"
SOURCE = AUDIT / "research-enrichment"
BASE = "b2291aac26a0e351e29d8762ae21b449a89b0044d4ee7a29d5b5087bf74bb141"
SKY = "nbp040-disc-psalm19-romans10-heavens"


def dump(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def rows(name, folder=SOURCE):
    return list(map(json.loads, (folder / (name + ".jsonl")).read_text().splitlines()))


def check(condition, message):
    if not condition:
        raise ValueError(message)


def baseline(current):
    """Recover the exact frozen input even in shallow clones, rejecting partial edits."""
    result = deepcopy(current)
    if "phase5c10" in result:
        result.pop("phase5c10")
        for item in reversed(rows("consolidation-ledger", OUT)):
            if item["applied_value"] is None:
                continue
            index = item["position"]
            check(result["observations"][index] == item["applied_value"], "Conflicting edit")
            if item["original_value"] is None:
                result["observations"].pop(index)
            else:
                result["observations"][index] = item["original_value"]
    check(sha256(dump(result).encode()).hexdigest() == BASE, "Conflicting edit to 9919ad14")
    return result


@cache
def reference(value):
    value = {"Jude 6": "Jude 1:6", "Obadiah 21": "Obadiah 1:21"}.get(value, value)
    check(nb.valid_reference(value), value)
    return nb.parse_scripture_reference(value, book_alias_lookup=nb.BOOK_ALIAS_LOOKUP)


def overlap(candidate, existing):
    def bounds(span):
        return ((span.start_chapter or 0, span.start_verse or 0),
                (span.end_chapter or span.start_chapter or 999, span.end_verse or span.start_verse or 999))
    left, right = reference(candidate), reference(existing)
    a, b = bounds(left)
    c, d = bounds(right)
    if left.book != right.book or b < c or d < a:
        return None
    if candidate == existing:
        return "exact"
    if (a, b) == (c, d):
        return "equivalent"
    if a >= c and b <= d:
        return "narrower"
    if c >= a and d <= b:
        return "broader"
    return "partial"


def coverage(archive):
    obs = archive["observations"]
    refs = [r["reference"] for x in obs for r in x["scripture_relationships"]]
    spans = [reference(r) for r in set(refs)]
    chapters = {(s.book, c) for s in spans if s.start_chapter
                for c in range(s.start_chapter, (s.end_chapter or s.start_chapter) + 1)}
    return dict(episodes=len(archive["episodes"]), observations=len(obs),
                contributing_episodes=len({x["episode_id"] for x in obs}),
                relationships=len(refs), distinct=len(spans),
                chapters=len(chapters), books=len({s.book for s in spans}))


def fold(text):
    return re.sub("[^a-z0-9]", "", unicodedata.normalize("NFKD", text).lower())


def inspect_pages(x, episode, terms, links, details):
    pages = verification.transcript_pages(episode, verification.TEXT_DIR_DEFAULT)
    numbers = verification.cited_page_numbers(x["source_locator"])
    dialogue = verification.dialogue_pages(pages)
    cited = {n: fold(dialogue[n-1]) for n in numbers}
    matches = {w: [n for n in cited if fold(w) in cited[n]] for w in terms}
    for word, hits in matches.items():
        if not hits:
            for n in numbers[:-1]:
                if fold(word) in cited[n] + cited[n+1]:
                    hits.extend([n, n+1])
    check(matches and all(matches.values()), (x["episode_number"], matches))
    speaker = verification.check_speaker(x, episode, pages)
    checks = {}
    for link in links:
        ref = nb.format_scripture_reference(reference(link["reference"]))
        finding = verification.relationship_pages(dialogue, ref)
        checks[link["relationship_id"]] = {k: sorted(set(finding[k]) & cited.keys())
                                           for k in ("verse_pages", "chapter_pages")}
    cues = {}
    for row in details:
        words = row.get("transliteration") or row.get("work")
        cues[row.get("insight_id") or row.get("connection_id")] = [
            n for n in cited if any(len(fold(w)) >= 4 and fold(w) in cited[n]
                                   for w in words.split(" / "))]
    return dict(matched_terms=matches, speaker_status=speaker["status"],
                labels=speaker["dialogue_labels"], reference_mentions=checks, literal_cues=cues)


def decide_links(links, review, prior, evidence):
    for link in links:
        rid, ref = link["relationship_id"], link["reference"]
        matches = [dict(r, overlap=overlap(ref, r["reference"]),
                        different_type=link["relationship_type"] != r["relationship_type"])
                   for r in prior if overlap(ref, r["reference"])]
        chosen = review["selected"].get(rid)
        applied = None
        cues = review.get("dialogue_cues", {}).get(rid, [])
        mentions = evidence["reference_mentions"][rid]
        if matches:
            reason = "Retain existing span and class. Alternate use stays in the cited proposal."
            status = "duplicate" if any(m["overlap"] in ("exact", "equivalent") for m in matches) else "overlap"
        elif chosen:
            check(overlap(chosen, ref) in ("exact", "equivalent", "narrower"), rid)
            check(mentions["verse_pages"] or (cues and all(evidence["matched_terms"][w] for w in cues)), rid)
            applied = dict(reference=chosen, relationship_type=link["relationship_type"])
            prior.append(applied)
            status = "accepted"
            reason = review["review"]
        elif review["decision"] in ("independent", "incorporated"):
            status = "rejected"
            reason = "Outside retained argument or exact boundaries unsupported on cited pages."
        else:
            status = "withheld"
            reason = review["review"]
        yield dict(link, normalized=nb.format_scripture_reference(reference(ref)),
                   dialogue_cues=cues, mentions=mentions, overlaps=matches, decision=status, applied=applied, reason=reason)


def queue(tasks, indices):
    existing = [dict(x, queue_id=x["unresolved_id"], priority="legacy", status="open",
                     additional_requests=[]) for x in records("unresolved-research.jsonl")
                if x["kind"] == "verification"]
    by_id = {x["queue_id"]: x for x in existing}
    for task in tasks:
        merge = {55: "us-14", 145: "us-02"}.get(indices[task["source_record_id"]])
        if merge:
            entry = by_id[merge]
            entry["additional_requests"].append(task)
            entry["scope"] = ("ev-038 via SRC-PS89 is indirect. Obtain Mullen and Veijola."
                              if merge == "us-14" else "ev-021 leaves Miller and the comparative survey open.")
            if task["priority"] == "high":
                entry["priority"] = "high"
        else:
            existing.append(task)
    return sorted(existing, key=lambda x: ("high", "legacy", "normal").index(x["priority"]))


def detail(row, index, context, evidence, review):
    if "insight_id" in row:
        kind = "speaker_lexical_argument"
        if index in (13, 14, 15, 34, 39, 54, 57, 62, 70, 101, 114, 128, 152):
            kind = "unresolved_grammar_or_reading"
        elif index in (24, 37, 47, 68, 72, 76, 81, 108, 127, 130, 156):
            kind = "proposed_etymology"
        elif index in (6, 7, 21, 26, 35, 42, 45, 63, 82, 84, 102, 106, 113, 140):
            kind = "interpretive_inference"
        key = row["insight_id"]
    else:
        key = row["connection_id"]
        category = row["category"]
        kind = "ancient_comparison"
        if "inscription" in category or "inscription" in row["work"].lower() or index == 118:
            kind = "historical_inscription"
        elif category in ("septuagint", "ancient_version", "targum"):
            kind = "ancient_translation"
        elif category.startswith("dead_sea") or category == "textual_witness":
            kind = "manuscript_witness"
        elif category in ("modern_forgery", "material_culture", "modern_reference_work"):
            kind = category
    cue = review["context_cues"].get(key)
    pages = evidence["matched_terms"][cue] if cue else evidence["literal_cues"][key]
    check(pages, key)
    return dict(row, **context, classification=kind, independently_verified=False,
                contextual_cue=cue, supporting_pages=pages,
                literal_cue_pages=evidence["literal_cues"][key], review_required=True)


FACETS = {
    "01": ["textual", "interpretive"], "02": ["literary", "thematic"],
    "03": ["historical", "interpretive"], "04": ["textual", "historical"],
    "05": ["literary", "interpretive"], "06": ["thematic", "literary"],
    "07": ["textual", "interpretive"], "08": ["historical", "thematic"],
    "09": ["interpretive"], "10": ["literary", "textual"], "11": ["literary"],
}
UNSUPPORTED = {
    ("discovery-trail-03-named-powers-behind-plague", "nbp114-draft-01"):
        "The Resheph identification is on hold. Siege signs alone do not establish it.",
    ("discovery-trail-08-gog-bashan-and-the-far-north", "nbp339-disc-matthew17-sinai-pattern"):
        "The retained Sinai analogy leaves the northern mountain unidentified.",
}
ROLES = {
    "nbp344-draft-01": "Compare Zion and the cosmic mountain. Miller’s negative historical claim remains open.",
    "nbp377-draft-01": "Compare the identity of the angel of the abyss. The 4Q280 argument remains on hold.",
    "nbp353-draft-01": "Test the proposed allusion to Exodus in the greeting.",
    "nbp308-draft-01": "Compare Hundley’s proposed shift in grammatical number in the calf story.",
    "nbp381-draft-01": "Ask what measuring might signify in a sanctuary vision.",
    "nbp389-draft-01": "Compare bowls of incense with bowls of judgment.",
}


def trails(mapping, observations, episodes, sources):
    previous = json.loads((DECISIONS / "research-trail-validation.json").read_text())
    result = {t["trail_id"]: t for t in previous}
    for t in previous:
        t["connection_type"] = "interpretive"
    for proposal in rows("proposed-research-trails") + rows("existing-trail-enrichments"):
        key = proposal.get("existing_trail_id") or proposal["trail_id"]
        if "existing_trail_id" in proposal:
            trail = result[key]
            trail["extension_id"] = proposal["trail_enrichment_id"]
        else:
            trail = result[key] = dict(trail_id=key, title=proposal["title"], status="draft",
                                       description=proposal["explanation"], steps=[], deferred_steps=[],
                                       connection_type=proposal["connection_type"], caveats=[])
        trail["caveats"].extend(proposal["competing_interpretations"] + proposal["qualifications"])
        seen = {s["observation_id"] for s in trail["steps"]}
        sequence = proposal["recommended_reading_sequence"]
        check([s["observation_id"] for s in sequence] == proposal["contributing_observation_ids"], key)
        members = {**sources, **observations}
        check({members[s["observation_id"]]["episode_id"] for s in sequence}
              == set(proposal["contributing_episode_ids"]), key)
        for s in sequence:
            eid = members[s["observation_id"]]["episode_id"]
            source = s["observation_id"]
            oid = mapping[source] if source in mapping else source
            check(episodes[eid]["episode_number"] == s["episode_number"], source)
            if (key, source) in UNSUPPORTED:
                trail["deferred_steps"].append(dict(s, reason=UNSUPPORTED[key, source]))
                continue
            if not oid or oid in seen:
                trail["deferred_steps"].append(dict(s, reason="held" if not oid else "duplicate"))
                continue
            check(observations[oid]["episode_id"] == eid, source)
            seen.add(oid)
            reason = ROLES.get(source, s["role"])
            if source in sources:
                reason = observations[oid].get("supplement", {}).get(
                    "explanation", observations[oid]["original_explanation"])
            trail["steps"].append(dict(order=len(seen), observation_id=oid,
                                       episode_number=s["episode_number"], source=source,
                                       linking_rationale=reason, relationship_type=proposal["connection_type"]))
    for trail in result.values():
        anchors = defaultdict(list)
        for step in trail["steps"]:
            oid = step["observation_id"]
            obs = observations[oid]
            check(episodes[obs["episode_id"]]["episode_number"] == step["episode_number"], oid)
            for r in obs["scripture_relationships"]:
                anchors[r["reference"]].append(oid)
        trail["anchors"] = dict(anchors)
        trail["caveats"].append("Read each step as its speaker’s position. Sequence suggests comparison, not agreement.")
        trail["facets"] = FACETS[key.split("-")[2]] if key.startswith("discovery") else [
            "interpretive", "historical" if key.startswith(("opus-trail-04", "opus-trail-07")) else "thematic"]
    return list(result.values())


def consolidate(current, *, inspect=False):
    digest = sha256(b"".join(path.read_bytes() for path in sorted(SOURCE.iterdir()))).hexdigest()
    check(digest == "33a301b52d3d8a8440a64bbc23ae94585a8657c593baffae2abc45fb4ad8c380",
          "Enrichment inputs differ from b2074c0d")
    archive = baseline(current)
    before = coverage(archive)
    public = nb.public_projection(archive)
    observations = archive["observations"]
    episodes = {x["id"]: x for x in archive["episodes"]}
    frozen = {x["observation_id"]: x for x in records("observation-map.jsonl")}
    positions = {x["id"]: i for i, x in enumerate(observations)}
    proposals = rows("proposed-observations") + rows("existing-observation-enrichments")
    reviews = rows("editorial-decisions", OUT)
    indices = {r["proposal_id"]: i for i, r in enumerate(reviews, 1)}
    evidence_rows = {} if inspect else {x["proposal_id"]: x for x in rows("page-checks", OUT)}
    groups = defaultdict(list)
    for name in ("proposed-scripture-relationships", "external-verification-queue",
                 "original-language-insights", "external-literature-connections"):
        for row in rows(name):
            check(row["source_record_id"] in indices, name)
            groups[row["source_record_id"], name].append(row)
    data = defaultdict(list)
    mapping = {}
    decisions = Counter()
    targets = Counter()
    for i, (x, review) in enumerate(zip(proposals, reviews, strict=True), 1):
        pid = x.get("enrichment_id") or x["proposed_observation_id"]
        check(pid == review["proposal_id"] and pid not in mapping, pid)
        target = x.get("existing_observation_id") or review.get("target")
        original = observations[positions[target]] if target else None
        eid = x["episode_id"]
        episode = episodes[eid]
        check(x["episode_number"] == episode["episode_number"], eid)
        decision = review["decision"]
        decisions[decision] += 1
        cross = original and original["episode_id"] != eid
        if "enrichment_id" in x:
            targets["cross_episode" if cross else frozen[target]["outcome"]] += 1
        oid = target
        if decision == "independent":
            check(not target and pid not in positions and x["source_url"] == episode["episode_url"], pid)
            oid = pid
        elif decision == "linked_duplicate":
            oid = mapping[SKY]
        elif decision.endswith("_hold") or decision == "separate_source":
            oid = None
        mapping[pid] = oid
        context = dict(proposal_id=pid, target_observation_id=target, observation_id=oid,
                       source_episode_id=eid, speaker=x["speaker"], source_locator=x["source_locator"],
                       decision=decision)
        data["proposal-observation-map"].append(context)
        if cross:
            check(decision in ("separate_source", "linked_duplicate"), pid)
            data["cross-episode-attributions"].append(dict(context, target_episode_id=original["episode_id"],
                                                          rationale=review["review"], claim=x["proposed_addition"]))
        if not oid:
            data["deferred-proposals"].append(dict(context, reason=review["review"]))
        links = groups[pid, "proposed-scripture-relationships"]
        language = groups[pid, "original-language-insights"]
        works = groups[pid, "external-literature-connections"]
        tasks = groups[pid, "external-verification-queue"]
        terms = (x.get("source_support_assessment") or x["supporting_evidence"])["matched_terms"]
        terms = list(terms or ["can't prove that", "Revelation 12"])
        for cues in review.get("dialogue_cues", {}).values():
            terms.extend(cues)
        terms.extend(review["context_cues"].values())
        if inspect:
            evidence = dict(proposal_id=pid, **inspect_pages(
                x, episode, terms, links, language + works))
        else:
            evidence = evidence_rows[pid]
        data["page-checks"].append(evidence)
        check(evidence["speaker_status"] == "consistent_with_transcript", pid)
        check(all(r["episode_id"] == eid and r["source_locator"] == x["source_locator"]
                  for r in language + works + links + tasks), pid)
        for row in language + works:
            key = "language-review-queue" if "insight_id" in row else "external-literature-review"
            data[key].append(detail(row, i, context, evidence, review))
        prior = list(original["scripture_relationships"]) if target else []
        if decision == "linked_duplicate":
            prior += observations[positions[SKY]]["scripture_relationships"]
        check(review["selected"].keys() <= {r["relationship_id"] for r in links}, pid)
        resolved = list(decide_links(links, review, prior, evidence))
        data["relationship-decisions"].extend(dict(r, observation_id=oid,
                                                     compared_target=target) for r in resolved)
        additions = [r["applied"] for r in resolved if r["applied"]]
        requirements = [r["queue_id"] for r in tasks] + [r["insight_id"] for r in language]
        requirements += [r["connection_id"] for r in works]
        applied = None
        check(not additions or decision in ("independent", "incorporated"), pid)
        if decision in ("independent", "incorporated"):
            grounding = dict(proposal_id=pid, source_locator=x["source_locator"], speaker=x["speaker"],
                             matched_terms=evidence["matched_terms"], verification_ids=requirements,
                             status="draft", human_reviewed=False, publication_status="withheld")
            checks = [dict(r["applied"], **r["mentions"], source_locator=x["source_locator"],
                           status="editorial_anchor", evidence=review["review"])
                      for r in resolved if r["applied"]]
            if target:
                check(not cross and "supplement" not in original, pid)
                applied = deepcopy(original)
                applied["supplement"] = dict(grounding, explanation=review["review"],
                                             qualifications=x.get("qualifications", x.get("interpretive_qualifications")))
                applied["scripture_relationships"].extend(additions)
                applied["automated_grounding"]["relationship_checks"].extend(checks)
            else:
                positions[pid] = len(observations)
                observations.append(None)
                applied = {k: x[k] for k in ("episode_id", "source_locator", "speaker", "research_domain",
                                             "interpretive_qualifications", "evidence_classification")}
                applied["interpretive_qualifications"] = [
                    "This is a draft account of the speaker’s argument. External claims and editorial forms remain unverified."
                ] + [q for q in x["interpretive_qualifications"] if not re.search(
                    r"supplied|last sentence|editorial|transcript|closing sentence", q, re.I)]
                applied.update(id=pid, original_explanation=review["review"],
                               official_source_url=episode["episode_url"], review_status="draft",
                               publication_status="withheld", scripture_relationships=additions,
                               automated_grounding=dict(grounding, relationship_checks=checks,
                                                        speaker_check={"status": evidence["speaker_status"]}))
            applied["scripture_relationship_count"] = len(applied["scripture_relationships"])
            observations[positions[oid]] = applied
        data["consolidation-ledger"].append(dict(
            context, position=positions.get(oid), original_value=original, proposed_value=x,
            applied_value=applied, evidence=review["review"], matched_terms=evidence["matched_terms"],
            remaining_verification=requirements, scope_findings={
                55: ["ev-038"], 107: ["ev-004", "ev-005"], 145: ["ev-021"]
            }.get(i, []), input_revision="9919ad14", proposal_revision="b2074c0d",
            compared_with=[k for k, v in frozen.items() if v["episode_id"] == eid]))
    data["external-verification-queue"] = queue(rows("external-verification-queue"), indices)
    paths = trails(mapping, {x["id"]: x for x in observations}, episodes, dict(zip(indices, proposals, strict=True)))
    data["consolidated-research-trails"] = paths
    after = coverage(archive)
    archive["phase5c10"] = dict(baseline="9919ad14", enrichment="b2074c0d", coverage=after,
                                status="draft", publication_eligible=0,
                                scope="Prior verification and workflow summaries describe Phase 5C.8.")
    check("phase5c10" not in current or current == archive, "Conflicting edit to consolidation")
    check(nb.public_projection(archive) == public, "Public projection changed")
    stats = dict(before=before, after=after, decisions=decisions, targets=targets,
                 relationships=Counter(x["decision"] for x in data["relationship-decisions"]),
                 trails=len(paths), steps=sum(len(t["steps"]) for t in paths),
                 queue=len(data["external-verification-queue"]), language=len(data["language-review-queue"]),
                 literature=len(data["external-literature-review"]),
                 public_sha256=sha256(dump(public).encode()).hexdigest())
    files = {OUT / (name + ".jsonl"): "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in entries)
             for name, entries in data.items()}
    files[OUT / "coverage-comparison.json"] = dump(stats)
    files[ROOT / ARCHIVE] = dump(archive)
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inspect", action="store_true", help="Recheck private local transcript pages")
    parser.add_argument("--apply", action="store_true", help="Write missing artifacts and advance frozen input")
    args = parser.parse_args()
    current = json.loads((ROOT / ARCHIVE).read_text())
    outputs = consolidate(current, inspect=args.inspect)
    for path, value in outputs.items():
        if args.apply and (not path.exists() or path == ROOT / ARCHIVE):
            continue
        check(path.read_text() == value, f"Conflicting edit to {path}")
    if args.apply:
        for path, value in outputs.items():
            if not path.exists() or path.read_text() != value:
                path.write_text(value)
    print(outputs[OUT / "coverage-comparison.json"])


if __name__ == "__main__":
    main()
