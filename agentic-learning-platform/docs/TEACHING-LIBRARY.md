# Shared teaching library

The library supplies reusable, traceable educational material to Planner, Tutor, and Assessment. Workers can call its read interface directly for subject and objective material. The library service owns cache and admission writes, which are scoped to shared teaching storage. The Orchestrator owns private learner data.

## Lookup and admission

- Query with subject tags, objective or topic, required depth, and optional source IDs. The library returns approved references, relevant sections, permitted excerpts when available, and a result of found, insufficient coverage, or unavailable.
- Use dynamic search for model-backed planning. Give priority 1 to university material, open textbooks, and recognized academic publishers. Give priority 2 to substantive educational websites, documentation, and other relevant web results. Relevance to the objective takes precedence over rank. Publisher domains help prioritize results and do not independently verify quality or coverage.
- For formal assessment use reviewed material with permitted excerpts. Search snippets support planning and grounded teaching only.
- Retain the approved version and its locator. Mark broken links or changed content for review. Serve a cached excerpt if its recorded approval and permissions still apply.
- Start with official university catalogs, syllabi, open courseware, and faculty-published course material hosted or endorsed by an approved university. Use an accessible textbook section through those sources when it meets the same checks. Treat course descriptions as evidence for course scope and use topic-level sources for teaching claims or answer keys.
- Keep generated reusable exercises or examples linked to their approved sources and identified as generated. A maintainer can review and admit them as teaching practice. University requirements and explanations trace to their original materials.

The workbench queries a trusted SearXNG JSON endpoint using bounded goal and milestone terms at publication and replanning. If the Planner identifies specific gaps, it can run a second search for the missing concepts before returning a coverage issue. For selected results the library tries to extract short, relevant portions of public HTTPS HTML pages. It verifies the DNS address before connecting, pins the connection to a public IPv4 address with hostname-verified TLS, and applies response, redirect, and size limits. Search snippets remain available when a page is unreadable. The Tutor first uses authored or catalogue material, then attempts to read the exact published objective URLs and uses exact-match search snippets as a fallback. The workspace distinguishes a direct page excerpt, a search excerpt, and reviewed material in its citations. An unavailable search remains retryable. Unusable evidence returns a coverage issue. Assessments continue to require explicitly reviewed material for the published objectives. [SearXNG search API](https://docs.searxng.org/dev/search_api.html)

## Records and provenance

Store source ID, title, institution, source URL, locator such as section or page, material type, topic tags, access date, approval status, rights or excerpt permission, and an optional permitted excerpt or version fingerprint. Store generated material with its type, source references, and review status. Learner messages, responses, identities, and assessment snapshots are private records.

Assessment preparation saves the permitted material needed for offline scoring or an independently checked original solution and its provenance. If appropriate material cannot be used in the saved attempt, return a grounding issue before showing the item. Retrieval inputs use educational topics and approved references.

## Initial source set

The software architecture fixture catalogue has brief paraphrased coverage notes for MIT readings
on [Specifications](https://ocw.mit.edu/ans7870/6/6.005/s16/classes/06-specifications/specs/),
[Designing Specifications](https://ocw.mit.edu/ans7870/6/6.005/s16/classes/07-designing-specs/),
and [Abstract Data Types](https://ocw.mit.edu/ans7870/6/6.005/s16/classes/12-abstract-data-types/).
It uses the CMU syllabus for course scope and a [CMU SEI trade-off analysis
report](https://www.sei.cmu.edu/library/steps-in-an-architecture-tradeoff-analysis-method-quality-attribute-models-and-analysis/)
for topic-level architecture analysis. The notes describe coverage and
are supplied in a separate field from permitted excerpts.
The Tutor can use a topic-level coverage note when the full source reference
matches a published objective. Exact-objective excerpts take precedence.
The Tutor limits instruction to the supported concepts and can report
insufficient coverage. Assessment continues to use its reviewed materials
for formal items and grading.

For the first two-course demo, use MIT’s course readings for interface specifications and modularity, and Carnegie Mellon’s architecture syllabus to justify outcomes around trade-offs. Select item-level support before generating an assessment. [MIT designing specifications](https://ocw.mit.edu/ans7870/6/6.005/s16/classes/07-designing-specs/) · [MIT abstraction and modularity](https://ocw.mit.edu/ans7870/6/6.005/s16/classes/12-abstract-data-types/) · [CMU architecture syllabus](https://mse.s3d.cmu.edu/0_documents/syllabi/sp2024/17633-sp2024-software-architecures-mseprof.pdf)

University examples in the Planner illustrate how sources inform different routes. Seed only materials that have a documented use and enough detail for the supported demo.
