# SEO and AI-search pass for public blog posts and web copy

This pass applies to public blog posts and public web copy. It runs in the same report as the prose gate. The prose gate takes priority.

Source: AgriciDaniel/claude-seo (MIT), read at commit 6be93f45064ffbadced572b5d5c95f55fd263af0 (v2.5.0, 2026-10-22).

## How the pass runs (one ruleset, one report)

1. **Write first, for the reader.** The draft is written under WRITING.md and gated by `check_passage.py` exactly as any public text is. SEO shapes nothing at this stage except the facts the page needs (who the author is, dates, sources).
2. **Then the SEO flags, as a second section of the same report.** For a confirmed public post or page, list the findings below as flags: each names the paragraph, field, or image, the rule number, and a decision for the reviewer. The pass never rewrites anything itself.
3. **Any text change that an SEO flag leads to is a new draft.** It is written by the selected drafter under the same brief and goes back through `check_passage.py` (including its mechanical and semantic checks) before it lands. A change that passes SEO but fails the slop gate is rejected, and the flag is closed as "declined: reads worse to people". Never keep a Google-friendly sentence that the gate fails.
4. **The slop gate has the last word.** Before the post or page is handed over, run `deslop.py` and `judgecheck.py` with `--kind public --data-class public --audience community --surface "web page"` (use `--kind marketing` for a product page) on the final text, after every SEO edit, not only before it.

The mechanical half runs as one command: `python tools/seo_check.py <page.html|post.md> [--kind public|marketing] [--no-judge] [--json]`. It prints the slop result first (deslop, then judgecheck unless skipped), then the mechanical SEO flags, and exits 1 on a slop failure; SEO flags alone never fail it. It refuses repo, README, changelog and docs paths. The judgment flags (12 to 29, and the meaning behind 1 to 11) need editorial review.

## Flags to raise

Page-level (public web pages):

1. Title is unique, descriptive, natural wording, no repeated keywords.
2. Meta description is unique and says what the page is worth, with no stock call to action.
3. One clear H1, then a logical hierarchy of descriptive subheadings.
4. A new page has a short, descriptive, hyphenated URL slug.
5. At publication review, flag a missing canonical or one that points away from the intended page.
6. Link to relevant existing pages with descriptive, varied anchors, and give a new page at least one incoming link.
7. Images explain or document something; none are there to fill a quota.
8. Alt text describes the image without forced keywords; decorative images get empty alt.
9. Oversized images and unsuitable formats are flagged separately from the prose.
10. Schema (Article or BlogPosting, WebPage) appears only where it matches the page, with truthful values and no placeholders.
11. FAQ content and FAQ markup are separate; promise no rich results.

Content quality:

12. The page answers its reader's question inside a subject the author can credibly cover.
13. The author and their background are identified where readers expect it; health, money, legal, and safety claims get closer scrutiny.
14. Experience claims are backed by real examples, methods, photos, or results.
15. The research process is explained when it helps readers judge reliability.
16. The page names its original contribution; length is not originality.
17. Vocabulary and depth match the audience; readability scores are diagnostics only.
18. The central answer comes early when that serves the reader; a deliberate narrative structure stays when it is the point.
19. Lists, tables, and a table of contents appear only where they help.
20. FAQs appear only for questions the page leaves unanswered.
21. Checkable claims cite primary sources; dates that matter are kept.
22. Publication and substantive-revision dates are shown; never fake freshness.
23. Flag filler, unsupported assertions, repetition, and reused structures, without treating them as proof of who wrote it.

AI-search readiness:

24. Treat GEO and AEO as reader-focused SEO: no special phrasing, no artificial chunks.
25. Important facts stand alone when quoted: name the subject, give conditions, keep attribution close.
26. Author, organization, and subject identities match between copy and schema.
27. llms.txt is optional, has no proven ranking weight, and is never required.
28. Crawler-access questions go to the publisher; separate search crawlers from training controls.
29. Describe readiness in plain terms; never promise citation gains.

## Dropped on purpose (these clash with his voice rules)

Word-count floors (flag a missing answer instead), keyword quotas and per-section mention counts, keywords in alt text, hard title and description character limits (kept as warnings only), mandatory closing calls to action, fixed answer lengths, definition-in-first-60-words and question-heading rules, template sections that pad a post, links-per-word targets, the Draft Cleanup auto-substitution, and the Community Footer. Never reintroduce one of these because a newer claude-seo release brings it back.

## Left out entirely

Paid data tools (DataForSEO, Ahrefs), plugins, hooks, installers and scripts, local business and e-commerce material, broad technical audits, backlink and social campaigns, and every numeric SEO score or citation-lift claim.
