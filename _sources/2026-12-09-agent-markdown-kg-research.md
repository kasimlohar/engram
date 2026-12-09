# Agent-Maintained Markdown Knowledge Graphs: Architecture, Empirical Evidence, and Production Engineering

An agent-maintained Markdown knowledge graph is a persistent,
version-controlled directory of plain-text Markdown files with
structured YAML frontmatter and explicit cross-links that an AI agent
continuously compiles, updates, and audits from immutable raw
sources<sup>1</sup>. Unlike conventional retrieval-augmented generation
(RAG), which treats documents as flat chunks and re-derives structure
from scratch on every query, this architecture shifts synthesis to
ingestion and offline maintenance<sup>2</sup>. Human operators curate
inputs, define structural rules, and approve high-stakes changes, while
language models execute the filing, cross-referencing, contradiction
flagging, and graph hygiene that historically caused human-maintained
wikis to collapse under their own maintenance burden<sup>4</sup>.

Between 2025 and late 2026, this pattern evolved from an individual
developer workflow into a broad industry standard. Andrej Karpathy's
April 4, 2026 "LLM Wiki" design note crystallized the three-layer model
(*raw sources*, *agent-owned wiki*, and *schema*)<sup>4</sup>, Google
Cloud formalized the portable wiki substrate via the **Open Knowledge
Format (OKF)** v0.1 (June 2026) and v0.2 (July 2026)<sup>4</sup>, and
leading agent runtimes—including Anthropic's file-based Memory Tool and
Claude Code<sup>4</sup>, Letta's Git-backed Context Repositories
(MemFS)<sup>15</sup>, and LangChain's self-correcting
OpenWiki<sup>17</sup>—converged on plain files in Git as a durable,
model-agnostic memory layer<sup>8</sup>.

The empirical evidence from 2026, however, tempers early enthusiasm with
sharp operational boundaries. Compiled Markdown graphs deliver major
gains on multi-document synthesis, cross-source dependency tracking, and
claim-level citation alignment—outperforming GraphRAG baselines on
multi-hop QA and lifting cross-document accuracy up to fivefold over
keyword search in a controlled vendor benchmark on synthetic insurance
policies<sup>20</sup>. Yet preregistered academic ablations and
production case studies expose four severe constraints: compiled wikis
offer **no measurable advantage over grep for single-fact
lookups**<sup>20</sup>; unconstrained agentic traversal can consume
**21.2× more query tokens** than single-round RAG<sup>21</sup>; capable
tool-using agents routinely **ignore monolithic index.md catalogs**
while documentation silently rots beneath code changes<sup>25</sup>; and
unguarded agent memory is highly vulnerable to **concurrent-write
corruption**, **context bloat**, and **persistent memory-poisoning
attacks** that exceeded 95% injection success in controlled query-only
evaluations<sup>20</sup>. Deploying an agent-maintained Markdown
knowledge graph in production therefore requires treating it not as a
folder of AI notes, but as a governed software repository backed by
typed schemas, deterministic code gates, source-hash grounding, and
hybrid indexing<sup>3</sup>.

## 1. The Compilation-First Shift in Agent Memory

Traditional RAG behaves like an interpreter: it splits raw documents
into vector chunks, fetches top-k fragments at query time, and
synthesizes an answer that disappears when the chat session
ends<sup>2</sup>. An agent-maintained Markdown knowledge graph behaves
like a compiler<sup>5</sup>. When a new source arrives—a research paper,
meeting transcript, pull request, or policy amendment—the agent reads it
once, extracts canonical entities and claims, revises affected pages,
flags contradictions against earlier entries, and commits the updated
graph as plain text<sup>2</sup>. High-value query answers can themselves
be filed back into the repository as new pages, converting exploratory
sessions into a compounding asset rather than disposable
transcripts<sup>4</sup>.

Karpathy framed this division of labor with an analogy that anchors
contemporary implementations: *"Obsidian is the IDE; the LLM is the
programmer; the wiki is the codebase"*<sup>4</sup>. Conceptually, the
architecture resolves an eight-decade bottleneck tracing back to
Vannevar Bush's Memex (1945) and Ward Cunningham's WikiWikiWeb (1995):
associative personal knowledge bases fail not because cross-linking
lacks value, but because manual filing scales worse than the utility of
reading<sup>4</sup>. Modern frontier models can ingest a source and
update 10 to 15 linked pages in one pass without fatigue<sup>5</sup>,
while plain Markdown guarantees that the knowledge base survives context
resets, diffs cleanly in Git pull requests, opens in any editor, and
migrates across model providers without proprietary lock-in<sup>8</sup>.

This architectural pivot accelerated across four converging industry
trajectories during 2025–2026. First, production coding harnesses moved
away from local vector databases toward direct filesystem navigation:
Boris Cherny, creator of Anthropic's Claude Code, noted on *The
Pragmatic Engineer Podcast* (March 2026) that early builds relied on
local vector-store RAG, which the team deleted in favor of agentic glob
and grep because vector indexes drifted out of sync and complicated
permissions and reliability<sup>4</sup>. Anthropic reinforced that
file-centric substrate by launching its client-side Memory Tool in beta
(September 2025)<sup>14</sup> and publishing a four-layer file-backed
consolidation study ("dreaming") in November 2026<sup>20</sup>. Second,
dedicated stateful-agent platforms followed suit: after reporting in
August 2025 that a file-backed agent reached 74.0% on
LoCoMo<sup>16</sup>, Letta (formerly MemGPT) rebuilt its core memory
layer in February 2026 as **Context Repositories (MemFS)**—a
Git-versioned directory of YAML-frontmatter Markdown files with no
vector index by default<sup>15</sup>.

At the same time, open formats and academic systems formalized both the
static representation and the reasoning loop. Following the adoption of
repository-level AGENTS.md instruction files across more than 60,000
projects under the Linux Foundation<sup>27</sup>, Google Cloud released
**OKF v0.1** (June 12, 2026) and **OKF v0.2** (July 24, 2026) to
standardize producer-consumer interoperability over Markdown
directories<sup>4</sup>. Codebase documentation products such as
Cognition's DeepWiki (50,000+ indexed public GitHub
repositories)<sup>2</sup>, Factory's AutoWiki<sup>2</sup>, Cline's
six-file Memory Bank<sup>41</sup>, and LangChain's OpenWiki<sup>17</sup>
demonstrated domain-specific compilation, while academic
frameworks—including **A-MEM** (NeurIPS 2025, Zettelkasten-inspired
dynamic linking)<sup>43</sup>, **Git Context Controller (GCC)**
(arXiv:2508.00031, versioned COMMIT/BRANCH/MERGE/CONTEXT operations
reaching 80.2% Pass@1 on SWE-Bench Verified, albeit with 110.7 average
tool calls versus 84.1 for the Folding Agent baseline)<sup>46</sup>, and
**LLM-Wiki / WikiLoop** (arXiv:2605.25480,
arXiv:2607.26604)<sup>22</sup>—formalized traversal and error repair.

Markdown knowledge graphs are nonetheless **not a universal substitute
for RAG or operational databases**<sup>2</sup>. As LangChain and
enterprise practitioners stress, wiki memory fits durable,
interconnected domain knowledge—architecture decisions, research
literature, regulatory mappings, and evolving theses—where multi-source
questions recur over weeks or months<sup>2</sup>. It is poorly suited
for high-frequency transactional event logs, ephemeral conversational
state, massive live document streams (tens of thousands of constantly
mutating files), or multi-tenant environments demanding fine-grained
row-level access control<sup>2</sup>.

## 2. Reference Architecture, Standards, and Graph Semantics

A production-grade Markdown knowledge graph extends Karpathy's
three-layer blueprint with an explicit operating layer and deterministic
code gates<sup>3</sup>. Enforcing strict boundaries between immutable
raw evidence, provisional staging drafts, and canonical entity nodes—and
validating transitions in deterministic code rather than agent prompts
alone—prevents minor extraction mistakes from cascading into
repository-wide corruption<sup>3</sup>.

<img src="./images/reference-architecture.png"
alt="Reference architecture: immutable sources flow through ingress gate into a compiled Markdown graph, then a write gate, schema/operating layer, and egress gate"
style="width:6.45833in;height:3.60417in" />

### Structural Anatomy of the Repository

Rather than nesting files inside lifecycle folders (such as active/ vs.
completed/) that force constant file moves and break references,
resilient Markdown graphs adopt an **entity-oriented layout with an
explicit operating layer**<sup>3</sup>. Every durable subject—a project,
concept, software service, stakeholder, or decision—owns one stable path
named literally after the entity (for instance,
Projects/Example-Project/Example-Project.md or
sales/metrics/weekly_active_users.md), eliminating generic filename
collisions like notes.md<sup>3</sup>.

|  |  |  |  |
|----|----|----|----|
| **Layer** | **Canonical Paths / Files** | **Mutability & Ownership** | **Core Architectural Role** |
| **Immutable Source Layer** | raw/ or \_Sources/, \_Inbox/ | Human or connector writes; agent **read-only**<sup>3</sup> | Preserves verbatim evidence (immutable: true), URLs, hashes, and transcripts so interpretations can always be re-audited or recompiled<sup>3</sup>. |
| **Provisional Staging Layer** | research/ or Workstream/ | Agent writes freely (status: draft)<sup>3</sup> | Buffers uncertain analyses, hypotheses, and multi-session synthesis prior to explicit promotion; prevents premature churn in canonical pages<sup>3</sup>. |
| **Canonical Graph Layer** | wiki/, articles/, or domain roots (Entities/, Concepts/, Projects/) | Agent maintains under **Write Gate**; human reviews high-stakes diffs<sup>3</sup> | Holds atomic, cross-linked Markdown nodes (~800–1,500 words each) with YAML frontmatter and typed edges<sup>3</sup>. |
| **Historical Snapshots** | \_Archive/ or dated snapshot notes | Read-only once captured (authoritative: false)<sup>3</sup> | Preserves point-in-time state on major transitions via as_of and superseded_by links without polluting live context<sup>3</sup>. |
| **Operating & Schema Layer** | AGENTS.md / CLAUDE.md, index.md (or domain MOCs), log.md, MEMORY.md, TASKS.md, DECISIONS.md | Human-owned constitution; agent updates operational logs & indexes<sup>3</sup> | Routes session startup, defines schemas and approval boundaries, supplies compact navigation pointers, and logs chronological operations<sup>3</sup>. |

Two operational refinements stand out from 2026 deployments. First,
splitting the wiki into **provisional (research/)** and **canonical
(articles/)** directories with an explicit consolidate promotion
workflow prevents agents from rewriting authoritative team references
every time an unsettled hypothesis appears—and keeps human reflections
out of the immutable raw/ layer<sup>52</sup>. Second, separating
**operating state** (MEMORY.md rolling context, TASKS.md queues,
DECISIONS.md logs, or Cline Memory Bank's six operational files
projectbrief.md, productContext.md, activeContext.md, systemPatterns.md,
techContext.md, and progress.md) from **durable domain entities**
prevents transient task churn from diluting long-term reference
nodes<sup>3</sup>.

### Emerging Specifications: OKF v0.2, mdbase, and Basic Memory

While early LLM wikis depended on bespoke per-vault prompt
rules<sup>11</sup>, three open specifications now anchor the Markdown
knowledge-graph design space, trading off minimal friction against
strict schema validation:

|  |  |  |  |  |
|----|----|----|----|----|
| **Dimension** | **Google OKF v0.2 (Jul 2026)** | **mdbase v0.3.0 (2026)** | **Basic Memory Grammar** | **Karpathy Pattern (Apr 2026)** |
| **Core Philosophy** | Minimally opinionated, vendor-neutral interchange spec<sup>11</sup> | Typed Markdown collections with strict JSON Schema contracts<sup>54</sup> | Local-first Markdown source + SQLite/Postgres operational mirror<sup>56</sup> | Abstract three-layer idea file customized per vault by the agent<sup>5</sup> |
| **Mandatory Frontmatter** | Only type (unregistered freeform string)<sup>13</sup> | Declared per \_types/\*.md JSON Schema (kind: mdbase.type)<sup>54</sup> | title, type, permalink (advisory Picoschema validation)<sup>56</sup> | None required; user/agent defined in CLAUDE.md<sup>5</sup> |
| **Provenance & Trust Model** | First-class sources\[\] + footnotes, generated, verified (3 derived trust tiers), status, stale_after, runtime Attested Computation<sup>13</sup> | Explicit frontmatter value states (missing vs null vs "" vs \[\]), lifecycle rules<sup>54</sup> | File checksum, mtime, db_version/file_version sync state machine<sup>57</sup> | Inline (source: raw/...) citations + log.md<sup>5</sup> |
| **Link & Edge Representation** | Standard Markdown links (bundle-relative /path.md recommended); consumers must tolerate broken links<sup>12</sup> | Wikilinks, Markdown links, and bare path strings in link-aware fields<sup>54</sup> | \- \[category\] obs + - relation_type \[\[Target\]\] parsed to SQL rows<sup>56</sup> | Untyped \[\[wikilinks\]\] (Obsidian-friendly)<sup>4</sup> |
| **Query & Validation Layer** | Static validators (type + reserved index.md/log.md); Cloud Knowledge Catalog ingestion<sup>12</sup> | CEL query expressions, saved view records, strict multi-type validation<sup>54</sup> | MCP tools (search_notes, build_context with depth/page_size), FTS5 + sqlite-vec<sup>56</sup> | Agent reads index.md or queries via local qmd / Dataview / Bases<sup>5</sup> |

Google Cloud's **OKF v0.2** (now hosted at
GoogleCloudPlatform/open-knowledge-format, replacing v0.1's timestamp
with generated.at) represents the most significant interoperability
milestone because it directly addresses the epistemic gap of v0.1:
knowing whether a machine-authored concept is still
trustworthy<sup>13</sup>. Using structured actor identifiers
(\<producer\>/\<version\>, human:\<id\>, process:\<id\>), consumers
deterministically derive three trust tiers—**Unverified** (missing
verified), **Machine-confirmed** (only non-human verifiers), and
**Human-reviewed** (at least one human: verifier)—alongside hard
expiration timestamps (now \>= stale_after) and per-claim markdown
footnote attribution keyed to sources\[\].id<sup>13</sup>. OKF v0.2 also
separates slow, doc-level verified policy assertions stored in Markdown
from type: Attested Computation runtime verification (executor.receipt,
attester.resource), which confirms individual execution results per call
without polluting static files<sup>13</sup>. The following illustrative
OKF v0.2 header demonstrates how these optional trust, provenance, and
freshness fields compose on a metric concept node<sup>11</sup>:

> YAML
>
> ---\
> type: Metric\
> title: Weekly Active Users\
> description: Unique customers with at least one completed order in a
> trailing 7-day window.\
> resource:
> https://console.cloud.google.com/bigquery?p=acme&d=sales&t=weekly_active_users\
> tags: \[sales, engagement, north-star\]\
> generated:\
> by: reference_agent/gemini-2.5-pro\
> at: 2026-07-28T10:15:00Z\
> verified:\
> \- by: human:ahormati\
> at: 2026-07-29T16:00:00Z\
> status: stable\
> stale_after: 2026-10-29T00:00:00Z\
> usage_window:\
> from: 2026-07-01T00:00:00Z\
> to: 2026-07-28T00:00:00Z\
> sources:\
> \- id: orders-table\
> resource: /tables/orders.md\
> title: Orders Master Table\
> usage_count: 1420\
> last_modified: 2026-07-25T08:00:00Z\
> ---

OKF's deliberate minimalism introduces an explicit limitation: because
type is an unregistered freeform string and all trust fields remain
optional (consumers must not reject documents omitting them), two teams
can ship conformant bundles whose definitions of "orders" silently
clash, resurrecting context assembly as vocabulary mapping<sup>13</sup>.
Teams needing closed-world type enforcement therefore layer stricter
schema contracts—such as mdbase \_types/ definitions, CUE schemas in
mdsmith, or LinkML models generating synchronized JSON Schema, Python
classes, and W3C SHACL shapes—over an OKF-compatible directory
layout<sup>54</sup>.

### Link Portability and Encoding Typed Relationships

Two representation decisions determine whether a directory of Markdown
notes operates as a traversable knowledge graph: **link portability**
and **edge typing**.

Standard CommonMark links (\[customers\](/tables/customers.md) or
\[other\](./other.md)) and double-bracket wikilinks (\[\[Customers\]\])
optimize for competing priorities<sup>13</sup>. Wikilinks are not part
of CommonMark; resolution rules diverge across tools (case sensitivity,
underscore mapping, path ambiguity), plain Markdown renderers leave them
broken, and moving or renaming files outside Obsidian silently strands
references<sup>64</sup>. Consequently, OKF v0.2 recommends
**bundle-relative standard Markdown links** starting with / because they
survive subdirectory reorganization, render natively on GitHub and
static site generators, and parse deterministically without an Obsidian
runtime<sup>12</sup>. When human-facing vaults retain wikilinks inside
Obsidian, applying Ward Cunningham's short noun-phrase discipline—using
specific 2–7 word page titles like \[\[Trust Establishment Protocol\]\]
instead of colliding single words like \[\[Security\]\]—reduces graph
noise, while heading anchors (\[\[File#Section\]\]) allow finer
granularity at the cost of fragile coupling to heading
text<sup>32</sup>.

More fundamentally, untyped links—Markdown or wikilink—encode only **one
bit of information**: that two notes touch<sup>66</sup>. They lack
queryable directionality (A reports_to B versus B reports_to A),
predicate filtering ("list every claim that *contradicts* Hypothesis
X"), and transitivity<sup>66</sup>. Five progressively expressive
patterns have emerged in 2026 to encode typed graph semantics in plain
text:

|  |  |  |  |
|----|----|----|----|
| **Pattern** | **Plain-Text Encoding Mechanism** | **Strengths & Best Use Case** | **Primary Operational Trade-Off** |
| **Dual-Layer Frontmatter + Inline Links** | Keep prose cross-links in the body; duplicate 3–5 load-bearing typed relations in YAML keys (owner:, depends_on:, supersedes:, related:)<sup>3</sup>. | Filterable by Obsidian Bases, agents, and CI scripts without parsing full note bodies<sup>68</sup>. | Requires discipline to keep YAML keys synchronized with prose edits<sup>69</sup>. |
| **Inline @type Synced to Frontmatter (obsidian-wikilink-types)** | Annotate wikilink aliases from a controlled predicate list (24 types, e.g., @supersedes, @contradicts, @evolution_of), auto-synced to YAML lists on save<sup>67</sup>. | Scales cleanly in hub-and-spoke vaults (demonstrated at 1,150+ notes and 4,700+ typed links to detect structural coverage holes)<sup>67</sup>. | Relies on Obsidian plugin or agent skill discipline for @type → YAML sync<sup>67</sup>. |
| **Structured Predicate Lists (myKG, Basic Memory)** | Dedicated \### Outgoing/### Incoming sections or bullet grammar (- \[\[Target\]\] - depends_on (0.95) or - relation_type \[\[Target\]\])<sup>57</sup>. | Embeds per-edge extractor confidence scores (0.95 vs. 0.65) or maps cleanly into SQLite/Postgres Relation tables<sup>56</sup>. | More rigid Markdown prose format; parser-dependent for advanced queries<sup>57</sup>. |
| **Relation-as-Note Reification (MemVector)** | Store each typed edge as a separate Markdown file under wiki/relations/ with edge type, both endpoint links, and plain-text rationale<sup>72</sup>. | Every relationship becomes first-class, inspectable, diffable, and carries rich justification<sup>72</sup>. | Multiplies file count in densely connected graphs<sup>72</sup>. |
| **Materialized Evidence Graphs (OpenWiki)** | Deterministically split source docs into paragraph primitives and materialize Markdown citations into typed edges (cites, supersedes, amends, refers_to, attaches_to, and inverses)<sup>23</sup>. | Zero extra LLM calls to build; enables exact locate() and expand(node, edges, hops) traversal with dramatic consistency gains<sup>23</sup>. | Requires a lightweight graph projection layer beside the Markdown files<sup>23</sup>. |

## 3. Core Lifecycle Operations: Ingestion, Resolution, and Offline Consolidation

A Markdown knowledge graph remains trustworthy only if its operational
loops actively manage incoming sources, merge duplicate entities, and
detect decay. Four interlocking workflows govern that lifecycle:
**ingestion**, **entity resolution**, **offline consolidation
("dreaming")**, and **deterministic self-correction**.

### The Ingestion Contract and the Cascade Debate

Resilient ingestion enforces a strict three-stage contract—**Preserve →
Digest → Derive**<sup>3</sup>:

1.  **Preserve:** Capture incoming material into \_Inbox/, validate
    provenance and deduplication, and store the verbatim text in
    \_Sources/ or raw/ with immutable: true and a SHA-256 content
    hash<sup>3</sup>. Rewriting a source into a summary before
    preserving the raw original destroys the audit trail needed to
    correct extraction errors later<sup>3</sup>.

2.  **Digest:** Extract structured facts, entity updates, and typed
    relationships into target domain nodes, linking every claim back to
    its raw source file (or exact line/paragraph span) and explicitly
    flagging conflicts via \> CONFLICT: callouts or contradicts edges
    rather than silently overwriting earlier beliefs<sup>3</sup>.

3.  **Derive and Log:** Append resulting action items or decisions to
    TASKS.md and DECISIONS.md, update the source node's digested_into
    back-pointers, refresh index.md or domain Maps of Content (MOCs),
    and append a dated record to log.md<sup>3</sup>.

Practitioners divide sharply over **write fan-out** during digestion. In
Karpathy's autonomous pattern, one ingested source updates **10 to 15
interconnected pages** in a single pass so synthesis stays immediately
integrated<sup>5</sup>. By contrast, cautious production designs—such as
Mathias Wolff's seven-decision vault architecture—ban automatic cascade
edits altogether, allowing ingestion to touch only a single target note
while queuing suspected adjacent-page impacts for a 30-minute weekly
human review<sup>69</sup>. That split reflects a fundamental reliability
trade-off: autonomous fan-out maximizes compilation speed for personal
research vaults, whereas single-note commits paired with human
validation queues prevent silent hallucination cascades in shared team
repositories<sup>31</sup>.

### Entity Resolution and Deduplication

Without formal entity resolution, LLM-maintained graphs fracture into
parallel duplicates. As HelixDB's 2026 engineering guide documents, LLM
extraction breaks identity in three recurring ways: **aliases**
("OpenAI", "Open AI Inc.", "the lab"), **type drift** (tagging the same
subject as Organization in one source and Product in another, causing
strict type filters to split it), and **context-free homonyms**
("Mercury" as planet, element, or company)<sup>74</sup>. Because bare
names and short-string embeddings cannot reliably prove identity,
**shared graph neighborhoods** supply the primary signal<sup>74</sup>.

Combining techniques from HelixDB's production resolution pipeline and
myKG's five-pass Markdown extractor yields a disciplined six-step
resolution workflow<sup>71</sup>:

1.  **Normalize and Multi-Key Block:** Lowercase strings, strip
    punctuation and corporate suffixes (Inc., LLC), fold Unicode, and
    build multiple blocking keys per entity (normalized full name, first
    token, phonetic or character n-gram key, soft coarse type, and hard
    identifiers like domains, emails, or tickers) to avoid O(n²) pair
    comparisons, splitting oversized blocks on common
    names<sup>74</sup>.

2.  **Generate Hybrid Candidates:** Take the union of top-k lexical
    matches (BM25 over names and aliases to catch spelling variants) and
    semantic vector matches over **context-enriched strings**
    (concatenating entity name, type, LLM description, and immediate
    neighbor names—never bare names alone), filtered to pairs sharing a
    block<sup>74</sup>.

3.  **Score Pairs with Graph Overlap and Hard Vetoes:** Weight Jaccard
    overlap of typed graph neighbors highest—valuing rare shared targets
    (FOUNDED_BY → Sam Altman) far above generic hubs (HEADQUARTERED_IN →
    United States)—while enforcing instant hard vetoes on mismatched
    domains, incompatible founding dates, or previously logged
    DIFFERENT_FROM edges<sup>74</sup>.

4.  **Apply a Three-Band Decision Policy:** Because false merges
    irreversibly destroy distinct entities while false links merely add
    one traversal hop, partition candidates into **High Bar (Merge)**,
    **Middle Band (Link via SAME_AS storing signal scores for later
    promotion)**, and **Low Bar (Ignore or log
    DIFFERENT_FROM)**<sup>74</sup>.

5.  **Preserve Reversible Provenance:** Track Mention records linking
    original surface strings, source IDs, and extraction runs to
    canonical entity IDs alongside merge evidence logs so erroneous
    merges can be unwound atomically<sup>74</sup>.

6.  **Commit Atomic Merges and Verify Orphans:** Append absorbed names
    into the canonical note's YAML aliases: list, rewire all incoming
    and outgoing links, deduplicate identical edges, and run a
    conservative orphan-connection pass that refuses to fabricate
    ungrounded links<sup>3</sup>.

### Offline Consolidation ("Dreaming") and Self-Correcting Forgetting

An append-only Markdown graph decays into noise unless background
routines actively consolidate, prune, and verify stored
claims<sup>17</sup>. Between 2025 and 2026, two complementary offline
maintenance paradigms matured: **sleep-time compute ("dreaming")** and
**evidence-anchored staleness runtimes**.

Researchers at Letta and UC Berkeley formalized **sleep-time compute**
(arXiv:2504.13171), dedicating idle compute between sessions to reason
over persistent context and compile a denser "learned context" ahead of
future questions<sup>20</sup>. On Stateful GSM-Symbolic and Stateful
AIME, sleep-time compute reduced test-time compute needed for equivalent
accuracy by roughly **5×**, lifted accuracy by **+13%** and **+18%**
respectively when scaling offline passes (with parallel passes showing
diminishing returns past k ≈ 5), and lowered average per-query cost by
**2.5×** when amortized across repeated questions over the same
context<sup>78</sup>. The paper also bounded the technique's usefulness:
sleep-time compute shines when upcoming queries are predictable from
persistent context, whereas unpredictable queries or high test-time
budgets on software engineering tasks (SWE-Features) can favor standard
test-time scaling because offline over-exploration sometimes led agents
to edit more files with lower precision<sup>78</sup>.

Anthropic operationalized background consolidation as **dreaming**
across four retained memory layers—searchable raw *Transcripts*, session
*Memory Notes*, interlinked *Memory Representations* (wikis), and
*Injected Context* (such as the top 200 lines or 25 KB of MEMORY.md
loaded at session start)<sup>20</sup>. A central operational rule
emerged from Anthropic's November 2026 research report: **consolidation
may rewrite a note only against recorded evidence (transcripts, code, or
test outputs), never against plausibility**<sup>76</sup>. In Anthropic's
Pokémon Red evaluation, Claude recorded an erroneous note placing the
Mt. Moon Pokémon Center on the east side and repeatedly fell off a
one-way ledge; an offline dreaming pass audited the note against the raw
session transcript and corrected it, enabling the repaired continuation
to reach Cerulean City at action 1,935 while the uncorrected run failed
to arrive<sup>20</sup>. Multi-pass dreaming also performed structural
graph repair—detecting 9 dead links pointing to a missing
escrow-agreement page, rewiring them to buyer-form-escrow-agreement, and
creating 3 missing index and structural pages<sup>20</sup>. Letta's
MemFS applies an analogous maintenance loop via a **memory
defragmentation skill** that backs up the repository and spawns a
subagent in an isolated Git worktree to split bloated files, merge
duplicates, and reorganize memory into 15–25 focused files<sup>15</sup>.

Pure LLM linting still leaves an unresolved vulnerability that LangChain
calls the **forgetting problem**: as underlying codebases or policies
mutate, once-accurate wiki claims go silently stale without crashing any
parser<sup>17</sup>. Two 2026 architectures turn forgetting into a
deterministic verification loop. First, LangChain's **OpenWiki Claims
Runtime** (August 2026) stores material factual claims in .claims/
sidecars bound to exact source line ranges
(repo://src/scheduler.ts#L393-L404) and content versions<sup>17</sup>.
Before every update, a deterministic, zero-LLM preflight hashes each
referenced code span; changed hashes durably flag dependent claims as
stale until an agent inspects the updated source and either refreshes
the evidence version or rewrites both the claim and Markdown prose
together—scaling update cost with the diff rather than total wiki size,
and writing OKF v0.2 verified frontmatter only after full claim
reconciliation<sup>17</sup>. Second, Ming et al.'s **LLM-Wiki**
(arXiv:2605.25480, May 2026) introduced a five-stage **Error Book**
(Discover → Attribute → Constrain → Inject → Verify & Close) pairing
deterministic code repairs (broken links, index sync) with LLM factual
repair and injecting learned constraints into subsequent compilation
batches<sup>73</sup>. Its successor, **WikiLoop** (arXiv:2607.26604,
July 2026), trained Builder and Navigator policies via reinforcement
learning against marginal downstream query utility, lifting AuthTrace
accuracy by **+6.3 points** (62.6 vs. LLM-Wiki, base) on Qwen3.5-9B
while reducing both query latency (16.90s → 15.76s) and full-wiki
construction tokens (194.00M → 185.15M)<sup>49</sup>.

## 4. Empirical Evaluation: Accuracy Gains, Token Economics, and Benchmark Realism

Assessing agent-maintained Markdown knowledge graphs in late 2026
requires separating **controlled architectural evaluations** from
**contested vendor leaderboards**. Across preregistered academic
studies, lab technical reports, and practitioner benchmarks, a clear
empirical pattern holds: compiled Markdown graphs substantially
outperform flat search on multi-document compositional reasoning, match
rather than beat grep on single-fact lookups, and trigger severe
token-cost multipliers whenever agentic traversal runs unconstrained.

<img src="./images/accuracy-token-economics.png"
alt="Compiled wikis surge on cross-source synthesis but multiply query token spend"
style="width:6.45833in;height:7.72917in" />

### Where Compiled Markdown Graphs Deliver Measurable Gains

Controlled experiments across 2026 confirm that pre-compiled graph
structure compounds as **compositional depth** rises, though most
commercial figures come from vendor or lab self-evaluations and must be
read with that provenance in mind. In LangChain's October 2026
evaluation over 111 synthetic insurance documents deliberately seeded
with amendments, contradictions, and outdated versions (scored against a
972-fact ledger, excluding the
$`4.15upfrontcompilationspendand\sim`$<!-- -->0.09/added document),
simple single-passage lookups showed parity between keyword grep (0.84
accuracy, \$0.020/correct, 9s) and OpenWiki (0.83, \$0.021/correct,
12s)<sup>23</sup>. On 50 cross-document dependency questions, however,
grep collapsed to 0.10 accuracy
(~$`0.55/correct),whereasOpenWikiclimbedroughlyfivefoldto0.52(\sim`$<!-- -->0.19/correct)—yet
run-to-run citation consistency dropped to 0.25<sup>23</sup>.
Materializing Markdown citations into a typed **Evidence Graph** yielded
a further **+27% relative accuracy increase** over the wiki alone,
**doubled citation consistency (+100%)**, cut median latency by **40%**,
and reduced cost per correct answer by **58%**<sup>23</sup>.

Anthropic's November 2026 vendor research report showed a remarkably
similar task-regime split on real corporate documents. As offline
dreaming scaled from 2M to 128M tokens (growing the wiki from 103 pages
and 766 links at 2 sessions to 222 pages and 12,893 links at 128
sessions), **Wiki + Search** rose from 54% to 61% on 25 corporate
questions while saving roughly **20,000 tokens per question**, whereas
Search Alone remained flat at 53% and Wiki Alone rose from 13% to
48%<sup>20</sup>. On 24 multi-document merger synthesis questions
involving judgment and math, Wiki + Search reached 87% compared to 73%
for Search Alone—while single-document fact retrieval again exhibited no
clear gain<sup>20</sup>.

Academic multi-hop evaluations reinforce why explicit Markdown pages
beat hierarchical clustering. Across the first 500 questions each of
HotpotQA, MuSiQue, and 2WikiMultiHopQA, Ming et al.'s LLM-Wiki
(arXiv:2605.25480) outperformed HippoRAG 2, LightRAG, and Microsoft
GraphRAG by **2.0 to 8.1 F1 points**, and beat HippoRAG 2 by **2.1
accuracy points** on AuthTrace<sup>81</sup>. Their controlled ablations
pinpointed the causal drivers: stripping the compiled Wiki pages back to
flat chunks dropped F1 by **6.1–7.0 points**, keeping the Wiki intact
while disabling iterative link traversal dropped F1 by **11.7–13.8
points**, and disabling the Error Book self-correction loop dropped F1
by **3.4–4.0 points**<sup>22</sup>. Hierarchical summarization baselines
like RAPTOR and GraphRAG lost granular entity names and explicit
relations during recursive summarization, whereas linked pages preserved
atomic evidence for step-by-step traversal<sup>81</sup>.

Compiled wikis also invert when contradictions get caught. In an October
2026 vendor head-to-head test by Octomind across three documents (2,327
words) containing conflicting September 1 vs. September 18 API
prompt-caching pricing claims, a Karpathy-style LLM Wiki governed by an
18-line AGENTS.md conflict rule caught **both contradictions
automatically at write time** (69s, \$0.07 ingest; 55s, \$0.034
query)<sup>10</sup>. Octobrain's fast local LanceDB hybrid memory server
(1.0–1.4s ingest; 1.5–2.2s query, no LLM call) retrieved both claims at
query time but **ranked the stale price higher** (0.88 vs. 0.85
relevance) because vector similarity ranks textual match rather than
recency or truth—resolving only after an explicit supersedes edge
demoted the stale record to 0.09<sup>10</sup>.

### The Preregistered Reality Check: Token Multipliers, Ignored Indexes, and the AGENTS.md Paradox

Three rigorous 2026 empirical investigations expose where naive wiki
deployments fail to deliver their promised savings. In a preregistered
comparison across 24 peer-reviewed papers (AI ethics and law, climate
science, precision medicine) and 13 six-tier questions using Claude Opus
4.7 (arXiv:2605.18490, May 2026), Theodore O. Cochran found that an
LLM-Compiled Wiki substantially beat single-round Vector RAG on
inter_paper_mapping (Δ = +6.625 on a 1–10 scale) and roughly doubled
post-hoc claim-citation alignment (**40.2%** supported cited claims vs.
**18.9%** for single-round RAG, and **51.9%** vs. **5.3%** on the
bias-check tier)<sup>21</sup>. However, structural_integrity (Δ = +1.625
after inter-rater adjustment between GPT-5.4 and Gemini 2.5 Pro) fell
slightly short of the preregistered +2.0 bar, holistic groundedness on
bias-check favored RAG (Δ = +0.667), and—most critically—the tool-using
wiki agent (allowed up to 30 turns) consumed **1,651,357 query tokens**
(127,028 tokens/question) versus **78,093 tokens** (6,007
tokens/question) for single-round RAG: a **21.2× query-token penalty**
that refuted the hypothesis that wikis are automatically cheaper to
query (ingest costs could not be adjudicated due to a prompt-cache
accounting issue)<sup>21</sup>. In an exploratory single-judge ablation,
**Decomposition-RAG** (splitting queries into 2–5 sub-questions) closed
~88% of the inter_paper_mapping gap and ~87.5% of the
structural_integrity gap at **3.4× lower query token cost** than the
Wiki (6.3× single-round RAG), though it failed to recover the Wiki's
claim-citation grounding (19.2% vs. 40.2%)<sup>21</sup>.

A second preregistered ablation by Cochran on a live 709-page
LLM-maintained Markdown wiki (arXiv:2607.04576, 960 runs with Claude
Opus 4.8) punctured a popular navigation myth: **during pilot testing,
the capable tool-using agent never loaded the ~150 KB monolithic
index.md catalog at all**, instead inferring probable page paths
directly from the query<sup>25</sup>. Retrofitting progressive
disclosure (compact per-page summaries plus a slug-validating retrieval
tool) still cut query cost by **30%** (-\$0.213/question) under protocol
constraints and **34%** (-\$0.263/question) under free self-routing
while maintaining non-inferior answer quality, because cleaner targeting
reduced pages cited per answer from 6.10 to 4.22 (-30.8%) and tool turns
from 4.98 to 4.45 (-10.6%)<sup>24</sup>. Yet Cochran's v2 abstract
flagged two sobering caveats: the headline **58% saving**
(-\$0.641/question) occurred only under forced catalog-preload—the one
condition where quality non-inferiority failed—and human-versus-model
rater agreement fell below the preregistered threshold<sup>26</sup>.
Production data from Cybiqon's 27-day monorepo case study (July 2026: 31
OKF concepts across 2,604 lines; 5,586 total documentation lines against
53,456 lines of code, or 10.4%) confirmed the same behavior in the wild:
coding agents bypassed the index in favor of grep and direct file reads,
**45% of concepts (14/31)** were never revised after seeding, and **87
code commits** accumulated beneath the stalest architecture
document<sup>26</sup>. Only concepts recording **decision
provenance**—why trade-offs were chosen, benchmarked routing logic, and
ruled-out failed approaches that code cannot express—paid for their
maintenance cost<sup>26</sup>.

The governing schema file itself exhibits a closely related paradox.
Across 438 coding tasks on SWE-bench Lite and AGENTbench, Gloaguen et
al. at ETH Zurich and LogicStar.ai (arXiv:2602.11988, February 2026)
found that **LLM-generated** AGENTS.md / CLAUDE.md files *lowered* task
success rates by ~3% while raising inference costs by **+20% on
average** (e.g., Sonnet-4.5 \$1.30 → \$1.51, GPT-5.2 \$0.32 → \$0.43),
and even developer-written files lifted success by only ~4% while still
increasing costs ~20% as agents executed 1.6–2.5× more tool calls to
satisfy instructions<sup>39</sup>. Three weeks earlier, Lulla et al.
(arXiv:2601.20404, January/March 2026) tested real merged GitHub pull
requests (≤100 lines of code, ≤5 modified files) and reported that a
root AGENTS.md cut median wall-clock runtime by **28.64%** and output
tokens by **16.58%** with comparable completion behavior—though they
explicitly left code correctness and alignment to future
work<sup>90</sup>. Read jointly, the two studies argue against
auto-generating verbose repository summaries and in favor of lean,
human-curated non-obvious constraints (exact build/test commands,
package managers, and sharp architectural traps)<sup>93</sup>.

### Token Amortization and Infrastructure Economics

No published study has established a universal ROI or break-even query
threshold for compiled knowledge graphs<sup>95</sup>. Nonetheless,
because compilation front-loads token expenditure into ingestion,
financial viability depends directly on how many cross-document queries
reuse a compiled corpus before it turns over. Modeling illustrative
ingest budgets of 25,000 to 60,000 tokens per source (reflecting
Karpathy's observed 10–15 touched pages per source<sup>5</sup>) against
Anthropic's vendor-reported ~20,000 token/query savings on corporate
multi-document tasks—and against naive full-context stuffing of
4,000-token sources—illustrates the amortization boundary<sup>20</sup>:

|  |  |  |  |  |
|----|----|----|----|----|
| **Illustrative Ingest Budget / Source** | **Corpus Size (S)** | **Total Compilation Spend** | **Break-Even Queries vs. Raw Search (at 20k tok/q saved)** | **Break-Even Queries vs. Full-Context Stuffing (4k tok/src vs. 20k wiki read)** |
| **25,000 tokens** | 100 sources | 2.50M tokens | 125 queries<sup>24</sup> | 6.6 queries<sup>24</sup> |
| **40,000 tokens** | 100 sources | 4.00M tokens | 200 queries<sup>24</sup> | 10.5 queries<sup>24</sup> |
| **60,000 tokens** | 100 sources | 6.00M tokens | 300 queries<sup>24</sup> | 15.8 queries<sup>24</sup> |
| **40,000 tokens** | 500 sources | 20.00M tokens | 1,000 queries<sup>24</sup> | 10.1 queries<sup>24</sup> |
| **60,000 tokens** | 500 sources | 30.00M tokens | 1,500 queries<sup>24</sup> | 15.2 queries<sup>24</sup> |

(Illustrative model: Break-even queries = (S × Ingest tokens/source) /
Query tokens saved, excluding ~10% periodic lint overhead; model
tiering—assigning smaller or open-weight models to classification,
linking, and linting while reserving frontier models for
synthesis—lowers dollar break-even further<sup>6</sup>.)

At multi-user SaaS scale, plain Markdown directories cannot serve
concurrent application traffic without a backing store, making
infrastructure cost comparisons against managed memory services
essential. A September 2026 practitioner cost model (Beri.net, checked
against vendor pricing on September 19, 2026) evaluated **10,000 monthly
active users** generating **200,000 writes and 200,000 reads per month**
(500,000 retained memories at ~350 bytes/turn)<sup>96</sup>.
**Postgres + pgvector** on Neon totaled $`163–`$**332/month all-in**
(\$155 Launch or \$324 Scale compute, \$7 for 20 GB HNSW storage, and
\$0.80 for 40M text-embedding-3-small tokens)<sup>96</sup>. **Zep
Cloud** fit its **\$375/month** Flex Plus tier (1 credit per 350
ingested bytes; doubling to **\$750/month** if turns averaged 700
bytes), **Mem0 Pro** (\$249/month) included 500,000 adds but capped
retrievals at **50,000/month** (4× below quota, requiring enterprise
pricing, while self-hosting Mem0 ran $`244–`$**413/month** including
~\$81/month in gpt-4o-mini extraction tokens), and **Letta Cloud**'s
\$0.10/active-agent fee reached **\$1,020/month** before a single LLM
token<sup>96</sup>.

### Skepticism Toward Memory Leaderboards

No independent, shared-harness evaluation has established a definitive
winner across file-based wikis, Mem0, Zep, and Letta<sup>27</sup>.
Nearly every widely circulated leaderboard score carries substantial
methodological caveats. Letta's celebrated **74.0%** LoCoMo filesystem
result (gpt-4o-mini, August 2025) is frequently misquoted as a
vectorless grep baseline; in reality, Letta's own post and an
independent code inspection of LoCoMoQAFileBenchmark show that uploaded
files were automatically embedded for semantic search_files retrieval
under constrained tool rules (search_files → answer_question), skipping
Category-5 adversarial questions, and paired only against Mem0's
self-reported 68.5% graph figure under an unmatched
harness<sup>37</sup>. Mem0 and Zep publicly audited each other's LoCoMo
protocols—leading Zep to revise an initial 84% claim down to **75.14% ±
0.17%** after an adversarial numerator/denominator bug, while Zep showed
Mem0 had misconfigured Zep's speaker roles, timestamps, and sequential
search calls<sup>96</sup>. On LongMemEval, Mem0 advertised **94.4%** on
its proprietary managed cloud platform (April 2026), whereas an
independent academic study (arXiv:2603.04814, March 2026) measured
open-source Mem0 at **49.0%**—a 45-point gap on the same
benchmark<sup>97</sup>.

The underlying benchmarks themselves suffer from noise and scale
ceilings. A public audit by Penfield Labs identified **99
score-corrupting gold-answer errors across 1,540 non-adversarial LoCoMo
questions (6.4%)**, alongside an LLM judge that accepted **62.81%** of
deliberately wrong answers<sup>96</sup>. Moreover, LoCoMo dialogues
(~16k–26k tokens) fit directly inside modern context windows where plain
full-context stuffing scores ~73%<sup>96</sup>; when tested at
multi-million-token scale on BEAM, Mem0 drops from 92.5% (LoCoMo) to
**64.1%** (1M tokens) and **48.6%** (10M tokens)<sup>96</sup>. Most
tellingly, **HaluMem** (EMNLP 2026, arXiv:2511.03506) evaluated
extraction, updating, and QA separately across 160k-token (Medium) and
1M-token (Long) histories, exposing severe write-path failure across
extraction-based stores: on Medium, Mem0 scored **42.91%** extraction
recall, **60.86%** memory accuracy, **25.50%** correct updates (74.02%
omission), and **53.02%** QA correctness; Mem0-Graph scored 43.28% /
61.86% / 24.50% / 54.66%; Supermemory scored 41.53% / 60.83% / 16.37% /
54.07%; Zep scored 47.28% correct updates and 55.47% QA correctness
(with MemOS faring best among tested systems at 74.07% recall, 62.11%
correct updates, and 67.23% QA correctness)<sup>108</sup>. At 1M tokens
(HaluMem-Long), Mem0 fell to **3.23%** extraction recall and **1.45%**
correct updates<sup>108</sup>. Conversely, Moorcheh AI's vendor-authored
**Memanto** paper (arXiv:2604.22085, April 2026) challenged LLM-mediated
graph extraction altogether, reporting 89.8% on LongMemEval, 87.1% on
LoCoMo, and 83.8% on DolphinBench with zero write-path LLM tokens by
pairing 13 typed memory categories with high-recall retrieval (expanding
retrieval k from 10 → 40 produced a +20.4 percentage-point jump on
LongMemEval)<sup>111</sup>. The practical lesson is consistent across
every independent audit: **do not select a memory layer from a vendor
leaderboard**<sup>96</sup>. Benchmark candidate designs on 10–20
realistic tasks from your own corpus, measuring accuracy, write-path
staleness, citation validity, and total token spend
together<sup>39</sup>.

## 5. Tooling Stack, Access Patterns, and the Scaling Ladder

Even a clean Markdown knowledge graph forfeits much of its token
efficiency if accessed through verbose middleware. Benchmarks from 2026
reveal a sharp engineering divide: **thin, filesystem-direct access
outperforms heavyweight protocol wrappers at small and medium scales**,
whereas deterministic derived indexes unlock enterprise scale without
giving up plain-text ownership<sup>64</sup>.

<img src="./images/tooling-access-token-cost.png"
alt="Plain filesystem tools match specialized MCP servers at a fraction of the token cost"
style="width:6.13542in;height:9.16667in" />

### Direct Filesystem Access vs. Obsidian MCP, REST Bridges, and CLI

Developers integrating coding agents (Claude Code, Codex, Cursor,
OpenClaw) with a Markdown vault choose among three access pathways with
sharply different reliability and token footprints<sup>64</sup>.
**Direct filesystem access**—letting CLI agents use native glob, grep,
read, and edit tools or mounting a direct-disk MCP server such as
@modelcontextprotocol/server-filesystem, @bitbonsai/mcpvault, or
seekstone—delivers roughly **2–5 ms** local disk latency (per
SharedBrain's November 2026 review), runs headlessly inside CI pipelines
and containers, and requires zero running GUI<sup>64</sup>. In
AgentSkillsHub's October 10, 2026 practitioner benchmark over a 560-note
headless vault (15 questions across five LongMemEval categories), Claude
Code using plain native file tools answered **15/15** using **32,109
tokens**<sup>117</sup>. Every operational skill or MCP wrapper tied on
accuracy (15/15) while burning **1.7× to 6.1× more tokens**—peaking at
**194,602 tokens** for obsidian-mcp because verbose search payloads
flooded the context window<sup>24</sup>.

By contrast, **Obsidian Local REST API bridges** (v4.0+ serving native
MCP at /mcp/, 872,000 plugin directory downloads) and the official
**Obsidian CLI** (released in Obsidian v1.12 in February 2026) offer
Obsidian-native search, active-note context, and heading-scoped
edits—but both **fail whenever the Obsidian desktop GUI is
closed**<sup>115</sup>. That desktop dependency broke 5 of 10 tools in
AgentSkillsHub's headless sandbox test (including mcp-obsidian,
obsidian-mcp-tools, and obsidian-mcp-server)<sup>117</sup>. REST bridges
also add ~15–40 ms local HTTPS overhead in typical vaults<sup>64</sup>,
and Seekstone's own 10,000-note benchmark reported warm search latency
of **5.6 ms** for its in-process disk indexer versus **732 ms** (~131×
slower) through REST proxies<sup>119</sup>. Teams should therefore
default to direct filesystem access for automated and headless agents,
reserving Obsidian CLI or REST plugins strictly for interactive desktop
sessions where active-editor awareness matters<sup>64</sup>.

On the human-inspection layer, Obsidian's core **Bases** plugin
(introduced in v1.9, adding native Kanban views in v1.14 in October 2026
and draggable filters in November 2026) now satisfies roughly 80% of
vault dashboarding needs natively over YAML frontmatter, allowing inline
property edits and Git-diffable .base YAML definitions<sup>61</sup>.
Because the community **Dataview** plugin has not shipped a release
since v0.5.70 (April 2025) and its planned successor Datacore stalled in
2026, storing typed relationships in standard YAML frontmatter (which
Bases reads natively) is far more resilient than Dataview-specific
inline key:: value syntax<sup>61</sup>.

### Adding Local Hybrid Search (qmd and Basic Memory)

Karpathy's personal research wiki operated cleanly on index.md alone up
to roughly **100 articles (~400,000 words)**<sup>5</sup>. Beyond a few
hundred pages, flat catalogs expand unmanageably and linear grep scans
miss paraphrased episodic concepts<sup>4</sup>. At that inflection
point, adding a **derived, disposable local index** over canonical
Markdown preserves zero lock-in while restoring semantic
recall<sup>56</sup>.

Two local-first tools exemplify this tier. **qmd** (created by Tobi
Lütke) stores an incremental, content-hashed index in a single SQLite
file (FTS5 BM25 + sqlite-vec) powered by three local GGUF models via
node-llama-cpp (EmbeddingGemma-300M, a 1.7B query-expansion model, and
Qwen3-Reranker-0.6B), exposed as both CLI and MCP server<sup>125</sup>.
It chunks along natural Markdown section breakpoints (targeting ~900
tokens) and blends retrieval and reranker scores using **position-aware
Reciprocal Rank Fusion** (75% retrieval / 25% reranker for ranks 1–3 to
protect exact matches; 60/40 for ranks 4–10; 40/60 for ranks
11+)<sup>126</sup>. In Infralovers' July 2026 internal benchmark across
17 verbatim session prompts (hit@5), qmd hybrid search ranked highest
overall (13/17, winning 10/12 episodic queries) ahead of a naive
raw-query grep baseline (10/17, though agentic keyword extraction hits
5/5 on exact coverage queries), vector-only (9/17), and BM25-only
(4/17)<sup>125</sup>. Crucially, **2 of the 4 hybrid misses were exact
hits initially surfaced by grep and BM25 that the LLM reranker demoted
below rank 5**<sup>125</sup>. Reliable setups therefore run qmd mcp
--http --daemon to avoid ~19-second cold model loads, re-run pure BM25
or grep whenever hybrid recall looks weak, and wire qmd update && qmd
embed into post-commit hooks so the index never rots
silently<sup>125</sup>.

**Basic Memory** pairs plain Markdown source files (frontmatter,
\[category\] observations, and relation_type \[\[Target\]\] links) with
a continuously synced SQLite (FTS5 + sqlite-vec + FastEmbed
bge-small-en-v1.5 + optional local cross-encoder reranker) or Postgres
(tsvector + pgvector) mirror<sup>56</sup>. Its MCP tools enforce bounded
retrieval (build_context limits depth, page_size, and max_related),
attach MCP behavior annotations (readOnlyHint, destructiveHint,
idempotentHint) for progressive tool discovery, and ship Claude Code
SessionStart and PreCompact hooks—though independent code reviewers note
its compaction checkpoints are deterministically clipped strings rather
than judge-verified summaries and it lacks built-in contradiction
resolution or decay<sup>56</sup>.

### The Four-Tier Scaling Ladder

Teams avoid premature infrastructure complexity by advancing across four
discrete architectural tiers only when measured corpus size, multi-hop
complexity, or compliance requirements demand it:

|  |  |  |  |  |
|----|----|----|----|----|
| **Scaling Tier** | **Corpus & Team Profile** | **Canonical Store & Derived Index** | **Query & Traversal Mechanism** | **Key Inflection Point / Trade-Off** |
| **Tier 1: Pure Plain-Text Graph** | \<100 sources / \<500 pages; individual or small dev repo<sup>4</sup> | Git-backed Markdown + OKF v0.2 YAML frontmatter + domain MOCs<sup>13</sup> | Native agent glob, grep, direct read<sup>4</sup> | Zero infrastructure and minimal token overhead (1.0×), but O(N) scans and O(k × N) multi-hop backlink traversals degrade past ~500 notes<sup>116</sup>. |
| **Tier 2: Derived Local Hybrid Index** | 500–10,000+ pages; personal second brain or engineering team<sup>119</sup> | Markdown on disk + derived local SQLite mirror (qmd, Basic Memory, Seekstone)<sup>56</sup> | Hybrid BM25 + vector + reranker, plus deterministic grep/BM25 fallback<sup>125</sup> | Sub-10 ms warm lexical lookups and strong episodic recall with full plain-text ownership; still lacks native multi-hop graph algorithms<sup>119</sup>. |
| **Tier 3: Deterministic Graph / Temporal Engine** | Large interconnected corpora requiring multi-hop analytics or time-travel<sup>116</sup> | Markdown synced deterministically to **Neo4j ki** (Document/Section/:LINKS_TO), **TerminusDB** (JSON-LD branch/diff/merge), or **Zep/Graphiti** (bi-temporal valid_from/valid_to)<sup>116</sup> | Native Cypher / WOQL variable-length paths, shortest path, centrality, deterministic GDS community detection, or as-of temporal queries<sup>116</sup> | ki builds structure-and-link graphs at **zero index LLM tokens** with flat query scaling<sup>116</sup>; Graphiti adds bi-temporal edge invalidation at higher LLM ingest and DB ops cost<sup>96</sup>. |
| **Tier 4: Governed Enterprise Knowledge Layer** | Multi-team, regulated, permissioned orgs + 10,000+ dynamic docs<sup>6</sup> | OKF v0.2 bundles synced to enterprise catalog (e.g., Google Cloud Knowledge Catalog) + RAG over dynamic archives + formal ontologies (**LinkML** → JSON Schema / **W3C SHACL** / **OWL 2**)<sup>6</sup> | Governed searchEntries/LookupContext, deterministic Ingress/Write/Egress RBAC gates, optional OWL reasoning & SHACL validation<sup>6</sup> | Solves cross-org discovery, PII redaction, GDPR erasure, and formal policy inference—at the cost of platform engineering and slower ontology evolution<sup>6</sup>. |

## 6. Failure Modes, Concurrency, and Adversarial Security

Autonomous writing into a Markdown knowledge graph degrades predictably
along three axes: **structural and epistemic decay**, **multi-agent
write collisions**, and **adversarial memory poisoning**. Production
reliability requires pairing frontier model judgment with deterministic
guardrails executed outside the LLM prompt<sup>6</sup>.

<img src="./images/failure-modes-security.png"
alt="Deterministic evidence grounding and frontier judgment curb memory drift"
style="width:5.73958in;height:9.16667in" />

### Structural Decay, Catastrophic Remembering, and Salience Failure

Empirical repository telemetry exposes an insidious accumulation dynamic
that Kushal Chakrabarti (arXiv:2608.11095, August/November 2026) termed
**catastrophic remembering**. Across 1,867 public repositories and
247,000 instruction lifetimes (as summarized in the paper and its
companion tooling), Markdown agent READMEs (AGENTS.md, CLAUDE.md,
copilot-instructions.md) more than tripled over their lifespan
(**+226%**, median 39 instructions, net **+4.9 instructions per
commit**)<sup>136</sup>. Rather than decaying through staleness, older
instructions became *less* likely to be deleted over time (log-hazard
**-0.032/commit**) and as additional contributors edited the file,
because the rule survives while the original rationale for adding it
evaporates<sup>137</sup>. Auditing whether an undocumented rule is safe
to remove scales exponentially with prompt size, causing roughly **77%
of instruction removals to occur via desperate wholesale
rewrites**<sup>137</sup>. Against practitioner estimates of an LLM
instruction-following ceiling near ~150–200 rules—beyond which adherence
degrades uniformly across all instructions<sup>27</sup>—unpruned schema
files steadily poison agent discipline. Recording an O(1) inline
rationale comment at add time ("why this rule exists and when it can
retire") alongside explicit stale_after dates eliminates guesswork
during cleanup<sup>13</sup>.

Unconstrained compilation also runs into **the Mapmaker Problem** and
sharp model-tier variance in salience judgment. In Anthropic's
vendor-reported legal-brief evaluation, unconstrained dreaming expanded
a 10-document, 115 KB corpus into a **68-page, 255-link, 203 KB
wiki—1.77× larger than the source corpus itself**<sup>20</sup>. Salience
discipline scales steeply with model capability: across ~10,000 steps of
Pokémon Red, Claude Sonnet 3.7 logged indiscriminate real-time minutiae
into **413 files across 225 folders (977,930 characters)** and earned 1
badge, whereas Fable 5 distilled strategic rules into **9 files across 2
folders plus global.md (43,406 characters—22.5× smaller)** and earned 4
badges, while Opus 5.5 kept a compact goal folder and beat the
game<sup>20</sup>. Similarly, on Anthropic's Continual Learning Bench
1.0 database task, persistent file memory raised frontier model rewards
by **+28% to +99%** (Opus 5.5 0.655 → 0.838, Sonnet 5 0.306 → 0.610),
whereas older Sonnet 4.6 required explicit prompts to read memory and
test theories (0.364 → 0.641)<sup>20</sup>. Telling frontier models to
*"record only failures"* backfired sharply (**-0.234** reward on Opus 5,
**-0.150** on Opus 4.7) by suppressing verified procedures and positive
heuristics<sup>20</sup>. Effective schemas therefore state **purpose and
hard size budgets** rather than narrow logging bans<sup>20</sup>.

At the epistemic level, critics of vanilla LLM Wikis identify four
deeper gaps: the absence of falsifiability filters, formal lifecycle
states (emergence → validation → crystallization → dormancy →
invalidation), automated negentropy (background immune sweeps against
redundancy and drift), and grounding diagnostics confirming the model
genuinely discriminates between concepts<sup>75</sup>. Cybiqon's
monorepo incident illustrates the operational stakes: a stale
integration concept mislabeled a polling endpoint as a webhook callback,
and the coding agent avoided a bug only because it *distrusted* the
documentation and checked source code directly<sup>26</sup>. Missing
documentation forces verification; **confidently wrong Markdown
suppresses verification**<sup>26</sup>. LangChain's OpenWiki Claims
Runtime demonstrates how deterministic code restores trust: over 2,000
evaluated claims across repository commit checkpoints (vendor
evaluation, not yet independently replicated), source-hash grounding
raised supported claims from **92.9% to 97.8%**, cut stale claims from
**3.5% to 0.5%**, eliminated hallucinations (**0.7% → 0%**), and drove a
single-checkpoint staleness spike (17% stale, 77% supported at T1) back
to 0% stale and 98% supported by T2<sup>17</sup>.

### Multi-Agent Concurrency and Sync Corruption

Plain Markdown files on a shared disk provide no native transaction
isolation, producing three distinct collision failures under concurrent
execution. First, **shared-file overwrites** destroy extracted
knowledge: in Anthropic's contract-extraction experiment, four parallel
agents editing a single shared table (provisions.md) overwrote one
another so only **41 of 57 graded facts (71.9%)** survived, whereas
assigning each agent its own single-contract file with verbatim quotes
preserved **57/57 (100%)**<sup>20</sup>. Second, **Git repository lock
contention** arises when parallel agents execute inside one working
tree, corrupting uncommitted edits and triggering .git/index.lock
failures<sup>53</sup>. Third, **consumer cloud sync engines** such as
iCloud Drive and Obsidian Sync generate Note (conflicted copy).md
duplicates or perform automatic line merges that silently break YAML
frontmatter whenever an agent batch-edits notes across synced
devices<sup>64</sup>.

The proven mitigation combines **single-writer file partitioning** (one
dedicated writer per entity file, never shared summary tables for
parallel jobs)<sup>20</sup> with **Git worktrees and serialized merge
queues**, the exact concurrency pattern adopted by Letta's MemFS memory
swarms and multi-agent coding setups<sup>15</sup>. Each background agent
operates inside an isolated persistent Git worktree on its own branch;
upon completion, an orchestrator serializes integration via acquire lock
→ rebase on main → run deterministic schema/link checks → merge →
release lock<sup>138</sup>.

### Adversarial Security: Memory Poisoning and Defense-in-Depth

Because an agent treats persistent memory as its own verified prior
experience (the *"semantic imitation heuristic"* identified by
MemoryGraft), poisoning a single Markdown node creates **cross-session,
cross-user persistence** far more dangerous than single-turn prompt
injection<sup>140</sup>. Two academic attack frameworks quantify the
threat surface. **MINJA** (Dong et al., arXiv:2503.03704) requires
**zero direct write access**—only standard user queries combining
indication prompts, bridging reasoning steps, and progressive
shortening<sup>28</sup>. Across GPT-4o-mini, Gemini-2.0-Flash, and
Llama-3.1-8B, MINJA achieved an average **98.2% injection success rate**
(\>95% across all tested configurations) and **76.8% average attack
success rate** (\>90% for GPT-4 on eICU and Webshop) with **\<2% benign
utility drop**, scattering poisoned entries invisibly across embedding
space<sup>28</sup>. (Follow-up evaluation by Sunil et al.,
arXiv:2601.05504, noted that Dong et al. tested relatively small initial
memory banks and fixed retrieval parameters, yet confirmed that
query-only poisoning remains a severe practical threat requiring layered
defenses<sup>142</sup>.) Complementary work on **AgentPoison** (Chen et
al., NeurIPS 2024) showed that directly injected optimized trigger
tokens achieved **\>80% average attack success** while evading
perplexity detectors<sup>140</sup>.

Hardening an agent-maintained Markdown graph against indirect prompt
injection (OWASP LLM01) and source poisoning (OWASP LLM03) requires
layered deterministic gates modeled on secure-llm-wiki, deepset's
enterprise control plane, and **A-MemGuard** (ICML 2026)<sup>6</sup>:

|  |  |  |
|----|----|----|
| **Control Layer** | **Mechanism & Specific Checks** | **Threat Mitigated** |
| **1. Deterministic Ingress Gate** | Source allowlisting; PII redaction; strip zero-width chars, bidirectional overrides, HTML comments, hidden CSS (display:none), and Base64 smuggling (sanitizer.py); assign domain trust tiers (trusted / semi-trusted / untrusted) via URI rules with **weakest-level propagation**<sup>6</sup>. | Obfuscated payloads, untrusted source ingestion, PII leakage into LLM context<sup>6</sup>. |
| **2. Isolated Extraction & 4-Eyes Review** | Wrap raw input in **nonce-delimiters** explicitly tagged as data; use **two distinct LLM models** for extraction vs. adversarial review (e.g., Haiku extracts, Sonnet reviews) operating **fail-closed** on any unparseable JSON verdict<sup>29</sup>. | Single-model indirect prompt injection and subtle rule-change hijacking<sup>29</sup>. |
| **3. Deterministic 5-Stage Write Gate & CI** | Verify sequentially: (1) zero sanitization flags, (2) non-empty provenance hash/URI, (3) low-trust claims cannot overwrite higher-trust pages, (4) clean 4-eyes review verdict, (5) embedding contradiction check routing conflicts to human escalation and failures to quarantine/<sup>29</sup>. Gate commits via mdsmith (token-budget rule MDS028 and CUE frontmatter schema MDS020), markdownlint-cli2, check-jsonschema/mdbase, lychee link checks, and gitleaks<sup>62</sup>. Use **GitHub Agentic Workflows (gh aw, GA Oct 2026)** to isolate read-only agent jobs from constrained safe-outputs writers<sup>150</sup>. | Silent wiki corruption, trust-escalation overwrites, broken links, malformed YAML, secret leaks<sup>6</sup>. |
| **4. Egress Gate & Runtime Consensus** | Filter retrieval results by user/agent RBAC **in code** prior to prompt injection (never rely on local agent prompts for confidentiality)<sup>6</sup>; wrap recalled Markdown in read-time nonce-delimiters<sup>29</sup>; partition namespaces per tenant<sup>141</sup>; for high-stakes shared memory, layer **A-MemGuard** (arXiv:2510.02373), which runs parallel reasoning-path consensus validation and lesson memory to cut ASR by **\>95%** (while budgeting for its added inference latency and false-positive risk flagged in peer review)<sup>146</sup>. | Cross-tenant data leaks, dormant MINJA payloads activating at read time, viral self-propagating agent loops<sup>6</sup>. |

## 7. Production Implementation Blueprint and Decision Playbook

Building a resilient agent-maintained Markdown knowledge graph means
avoiding premature graph databases, multi-agent swarms, and heavy MCP
middleware on day one. Apply this seven-step progressive blueprint
calibrated to the 2026 empirical record:

1.  **Validate Architectural Fit First:** Adopt a Markdown knowledge
    graph when your workload involves recurring multi-source synthesis,
    evolving architectural or policy decisions, or long-horizon research
    where human inspectability matters<sup>2</sup>. Keep the workflow
    stateless—or rely on plain grep / RAG—for independent single-turn
    tasks, point-fact lookups over clean codebases, or high-churn
    transactional logs<sup>2</sup>. Inside software repositories,
    compile **decision provenance, benchmarked trade-offs, and failed
    approaches**—never mirror code structure that changes with every
    commit<sup>26</sup>.

2.  **Establish a Minimal, Portable Foundation:** Initialize a Git
    repository using an **OKF v0.2–compatible** directory layout:
    immutable \_Sources/ (or raw/), provisional research/, canonical
    domain folders (Entities/, Concepts/, Projects/), and
    \_Archive/<sup>3</sup>. Standardize YAML frontmatter around type,
    sources (with id for footnote citations), generated, verified,
    status, and stale_after<sup>13</sup>. Prefer bundle-relative
    standard Markdown links (/concepts/foo.md) over wikilinks unless the
    team standardizes exclusively on Obsidian, and duplicate the 3–5
    core typed relationships (depends_on, supersedes, contradicts,
    owner) into YAML frontmatter<sup>12</sup>.

3.  **Start AGENTS.md Minimal and Document Every Rule's Rationale:**
    Guided by ETH Zurich's evaluation and Chakrabarti's
    catastrophic-remembering findings, never auto-generate a sprawling
    AGENTS.md or CLAUDE.md<sup>39</sup>. Begin with only the directory
    router, workflow definitions (Ingest, Query, Lint), and explicit
    approval boundaries; add a rule only after witnessing a repeated
    failure, attach an inline comment recording *why* it exists, and
    prune aggressively well below ~150 instructions<sup>27</sup>.

4.  **Enforce Deterministic Gates in Code Before Scaling Writes:** Wire
    pre-commit hooks and CI checks (mdsmith or markdownlint-cli2,
    YAML/JSON Schema or mdbase validation, lychee link verification,
    gitleaks, and deterministic source-span hashing modeled on
    OpenWiki's Claims Runtime)<sup>6</sup>. Route untrusted web sources
    through sanitization and quarantine prior to promotion, require
    explicit human pull-request review for canonical or high-stakes
    pages, and enforce single-writer file partitioning inside isolated
    Git worktrees whenever multiple agents run concurrently<sup>6</sup>.

5.  **Default to Native File Tools; Add Derived Search Around ~300–500
    Pages:** Skip desktop-bound REST MCP bridges in automated
    workflows<sup>64</sup>. Let coding agents navigate small-to-medium
    repositories via native glob, grep, and read paired with localized
    domain MOCs rather than a bloated monolithic index<sup>69</sup>.
    Once corpus size outgrows direct scanning, layer a derived local
    hybrid index (qmd running in HTTP daemon mode or Basic Memory) with
    an explicit pure-BM25/grep fallback to recover exact hits buried by
    rerankers<sup>125</sup>.

6.  **Schedule Offline Consolidation Anchored Strictly to Evidence:**
    Run nightly or weekly background passes (via cron, Letta sleep-time
    agents, or GitHub Agentic Workflows) that revise notes solely
    against raw transcripts, code diffs, and source hashes—never
    speculative plausibility—repairing broken links, surfacing
    contradictions, enforcing strict size budgets against Mapmaker
    bloat, and defragmenting sprawling files<sup>15</sup>.

7.  **Graduate to Graph Engines and Governed Catalogs Only on Measured
    Bottlenecks:** Instrument four metrics from the first ingest: **cost
    per ingest**, **cost and latency per query**, **claim staleness
    rate**, and **task accuracy versus a no-wiki control
    baseline**<sup>6</sup>. Tier models deliberately (smaller or
    open-weight models for classification, linking, and linting;
    frontier models reserved for cross-document synthesis)<sup>6</sup>.
    Project the Markdown corpus into a deterministic Neo4j ki graph, a
    bi-temporal engine like Graphiti, or a governed enterprise catalog
    only when measured workloads prove the need for native multi-hop
    analytics, historical time-travel, or organization-wide
    RBAC<sup>6</sup>.

#### Works cited

1.  OKF Graph Wiki — Agent-Maintained Knowledge Graph for Context,
    [<u>https://gist.github.com/VivianBalakrishnan/83d1ea5f929d0ae51bca7fe25129b0d7</u>](https://gist.github.com/VivianBalakrishnan/83d1ea5f929d0ae51bca7fe25129b0d7)

2.  Wiki Memory: File-Based Memory for AI Agents - LangChain,
    [<u>https://www.langchain.com/blog/wiki-memory</u>](https://www.langchain.com/blog/wiki-memory)

3.  Building an LLM-Operated Markdown Knowledge Graph - Liran Tal,
    [<u>https://lirantal.com/blog/practical-second-brain-llm-markdown-knowledge-graph</u>](https://lirantal.com/blog/practical-second-brain-llm-markdown-knowledge-graph)

4.  LLM Wiki Explained (2026): Karpathy, Google OKF, and RAG,
    [<u>https://www.taskade.com/blog/llm-wiki-explained</u>](https://www.taskade.com/blog/llm-wiki-explained)

5.  LLM Wiki - Karpathy - GitHub Gist,
    [<u>https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f</u>](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f)

6.  What Is an LLM Wiki? How to Build a Governed, Self-Improving,
    [<u>https://www.deepset.ai/blog/llm-wiki</u>](https://www.deepset.ai/blog/llm-wiki)

7.  LLM Wiki: A New AI Knowledge Architecture in 2026 - DataCamp,
    [<u>https://www.datacamp.com/blog/llm-wiki</u>](https://www.datacamp.com/blog/llm-wiki)

8.  The Karpathy-Style Wiki: A Knowledge Base Your AI Maintains,
    [<u>https://mdflow.cz/blog/karpathy-style-wiki</u>](https://mdflow.cz/blog/karpathy-style-wiki)

9.  LLM-Wiki 2026: How Karpathy's Patterns Revolutionize the Personal,
    [<u>https://blog.saaro.net/en/llm-wiki-2026-wie-karpathys-pattern-die-persoenliche-wissens</u>](https://blog.saaro.net/en/llm-wiki-2026-wie-karpathys-pattern-die-persoenliche-wissens)

10. Let Your Agent Keep Its Own Notes (and When Real Memory Wins),
    [<u>https://octomind.run/blog/llm-wiki-vs-agent-memory</u>](https://octomind.run/blog/llm-wiki-vs-agent-memory)

11. Open Knowledge Format (OKF): Google AI Agent Standard,
    [<u>https://explainx.ai/blog/google-open-knowledge-format-okf-ai-agents-2026</u>](https://explainx.ai/blog/google-open-knowledge-format-okf-ai-agents-2026)

12. Open Knowledge Format (OKF) Spec — Annotated Guide, v0.3,
    [<u>https://okf.md/spec/</u>](https://okf.md/spec/)

13. knowledge-catalog/okf/SPEC.md at main - GitHub,
    [<u>https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md</u>](https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md)

14. Exploring Anthropic's Memory Tool - Leonie Monigatti,
    [<u>https://www.leoniemonigatti.com/blog/claude-memory-tool.html</u>](https://www.leoniemonigatti.com/blog/claude-memory-tool.html)

15. Introducing Context Repositories: Git-based Memory for Coding,
    [<u>https://www.letta.com/blog/context-repositories/</u>](https://www.letta.com/blog/context-repositories/)

16. ai-memory/docs/research-2026-landscape.md at main - GitHub,
    [<u>https://github.com/akitaonrails/ai-memory/blob/main/docs/research-2026-landscape.md</u>](https://github.com/akitaonrails/ai-memory/blob/main/docs/research-2026-landscape.md)

17. Building Self-Correcting Memory in OpenWiki - LangChain,
    [<u>https://www.langchain.com/blog/self-correcting-memory-openwiki</u>](https://www.langchain.com/blog/self-correcting-memory-openwiki)

18. langchain-ai/openwiki - DeepWiki,
    [<u>https://deepwiki.com/langchain-ai/openwiki</u>](https://deepwiki.com/langchain-ai/openwiki)

19. How LLM applications learned to remember,
    [<u>https://nithinanil.com/blog/how-llm-applications-learned-to-remember</u>](https://nithinanil.com/blog/how-llm-applications-learned-to-remember)

20. The components of agent memory - Anthropic,
    [<u>https://www.anthropic.com/research/components-of-agent-memory</u>](https://www.anthropic.com/research/components-of-agent-memory)

21. \[Literature Review\] Vector RAG vs LLM-Compiled Wiki - Moonlight,
    [<u>https://www.themoonlight.io/en/review/vector-rag-vs-llm-compiled-wiki-a-preregistered-comparison-on-a-small-multi-domain-research</u>](https://www.themoonlight.io/en/review/vector-rag-vs-llm-compiled-wiki-a-preregistered-comparison-on-a-small-multi-domain-research)

22. Self-Evolving Agent-Native Retrieval via LLM-Wiki - arXiv,
    [<u>https://arxiv.org/html/2605.25480v2</u>](https://arxiv.org/html/2605.25480v2)

23. How to build evidence-grounded agent memory with OpenWiki and,
    [<u>https://www.langchain.com/blog/building-agent-memory-openwiki-graphs</u>](https://www.langchain.com/blog/building-agent-memory-openwiki-graphs)

24. [<u>unknown_url</u>](http://docs.google.com/unknown_url)

25. (PDF) Progressive Disclosure for LLM-Maintained Wiki Knowledge,
    [<u>https://www.researchgate.net/publication/408521071_Progressive_Disclosure_for_LLM-Maintained_Wiki_Knowledge_Bases_a_Preregistered_Ablation</u>](https://www.researchgate.net/publication/408521071_Progressive_Disclosure_for_LLM-Maintained_Wiki_Knowledge_Bases_a_Preregistered_Ablation)

26. We built our AI agents a wiki. They went straight to grep. -
    Cybiqon,
    [<u>https://cybiqon.in/lab/we-built-a-wiki-our-ai-agents-ignored-it</u>](https://cybiqon.in/lab/we-built-a-wiki-our-ai-agents-ignored-it)

27. Forget RAG: The Best AI Agent Memory Is a Plain Text File \|
    voxos.ai,
    [<u>https://voxos.ai/blog/how-to-give-ai-coding-agents-long-term-m/index.html</u>](https://voxos.ai/blog/how-to-give-ai-coding-agents-long-term-m/index.html)

28. A Practical Memory Injection Attack against LLM Agents - arXiv,
    [<u>https://arxiv.org/html/2503.03704v1</u>](https://arxiv.org/html/2503.03704v1)

29. [<u>https://github.com/NicoBleh/secure-llm-wiki</u>](https://github.com/NicoBleh/secure-llm-wiki)

30. LLM Wiki vs RAG vs Knowledge Graph: Which Memory Layer to Use,
    [<u>https://infranodus.com/about/rag-vs-llm-wiki</u>](https://infranodus.com/about/rag-vs-llm-wiki)

31. Karpathy's LLM Wiki: What It Is and How It Works - Unabyss,
    [<u>https://unabyss.com/blog/what-is-karpathys-llm-wiki</u>](https://unabyss.com/blog/what-is-karpathys-llm-wiki)

32. Wikilinks and Named Edges — Agent Reference Guide ... - GitHub Gist,
    [<u>https://gist.github.com/ChristopherA/151aefa6a6bde1ce4fa6b1182656cebe</u>](https://gist.github.com/ChristopherA/151aefa6a6bde1ce4fa6b1182656cebe)

33. knowledge-catalog/okf/README.md at main - GitHub,
    [<u>https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/README.md</u>](https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/README.md)

34. BORIS CHERNY \| Agentic Search Beat the Vector Database,
    [<u>https://www.youtube.com/shorts/ZozwujOcP8w</u>](https://www.youtube.com/shorts/ZozwujOcP8w)

35. Boris on The Pragmatic Engineer - Claude Code Pirates - Skool,
    [<u>https://www.skool.com/claude-code-pirates-8106/boris-on-the-pragmatic-engineer-the-engineering-behind-claude-code</u>](https://www.skool.com/claude-code-pirates-8106/boris-on-the-pragmatic-engineer-the-engineering-behind-claude-code)

36. Agent Memory Consolidation - Cameron.stream,
    [<u>https://cameron.stream/knowledge/agent-memory-consolidation</u>](https://cameron.stream/knowledge/agent-memory-consolidation)

37. Benchmarking AI Agent Memory: Is a Filesystem All You Need? - Letta,
    [<u>https://www.letta.com/blog/benchmarking-ai-agent-memory/</u>](https://www.letta.com/blog/benchmarking-ai-agent-memory/)

38. Letta's Next Phase,
    [<u>https://www.letta.com/blog/our-next-phase/</u>](https://www.letta.com/blog/our-next-phase/)

39. Claude.md Don't Work: ETH Zurich Study Shows Context Files,
    [<u>https://medium.com/@reliabledataengineering/claude-md-dont-work-eth-zurich-study-shows-context-files-reduce-success-rates-by-3-1518cac80929</u>](https://medium.com/@reliabledataengineering/claude-md-dont-work-eth-zurich-study-shows-context-files-reduce-success-rates-by-3-1518cac80929)

40. DeepWiki: AI docs for any repo - Cognition,
    [<u>https://cognition.com/blog/deepwiki</u>](https://cognition.com/blog/deepwiki)

41. cline/docs/best-practices/memory-bank.mdx at main - GitHub,
    [<u>https://github.com/cline/cline/blob/main/docs/best-practices/memory-bank.mdx</u>](https://github.com/cline/cline/blob/main/docs/best-practices/memory-bank.mdx)

42. prompts/.clinerules/memory-bank.md at main · cline/prompts · GitHub,
    [<u>https://github.com/cline/prompts/blob/main/.clinerules/memory-bank.md?ref=cline.ghost.io</u>](https://github.com/cline/prompts/blob/main/.clinerules/memory-bank.md?ref=cline.ghost.io)

43. \[2502.12110\] A-MEM: Agentic Memory for LLM Agents - arXiv,
    [<u>https://arxiv.org/abs/2502.12110</u>](https://arxiv.org/abs/2502.12110)

44. A-Mem: Agentic Memory for LLM Agents - arXiv,
    [<u>https://arxiv.org/html/2502.12110v10</u>](https://arxiv.org/html/2502.12110v10)

45. A-MEM: Agentic Memory for LLM Agents - arXiv,
    [<u>https://arxiv.org/pdf/2502.12110</u>](https://arxiv.org/pdf/2502.12110)

46. Manage the Context of LLM-based Agents like Git - arXiv,
    [<u>https://arxiv.org/abs/2508.00031</u>](https://arxiv.org/abs/2508.00031)

47. Manage the Context of LLM-based Agents like Git,
    [<u>https://www.alphaxiv.org/abs/2508.00031</u>](https://www.alphaxiv.org/abs/2508.00031)

48. Self-Evolving Agent-Native Retrieval via LLM-Wiki - arXiv,
    [<u>https://arxiv.org/abs/2605.25480</u>](https://arxiv.org/abs/2605.25480)

49. WikiLoop: Jointly Learning to Build and Navigate Agent-Native Wikis,
    [<u>https://arxiv.org/html/2607.26604v1</u>](https://arxiv.org/html/2607.26604v1)

50. Google's OKF, Explained and Put to Work \| by Saurabh - Medium,
    [<u>https://medium.com/@saurabhraj042/googles-okf-explained-and-put-to-work-f82891fd5ef8?postPublishedType=initial&fbclid=PAT01DUAUs-mdleHRuA2FlbQIxMABwZG9mAnNydGMGYXBwX2lkDzU2NzA2NzM0MzM1MjQyNwABpyEhomQpVDiQ5gFWZukmlXUHmYWtbhV7So-JgKIkZCFzjSfqk7mJNpe7Cl8R_aem_eRsj3Ee2fvtuK2uKbvPLBA</u>](https://medium.com/@saurabhraj042/googles-okf-explained-and-put-to-work-f82891fd5ef8?postPublishedType=initial&fbclid=PAT01DUAUs-mdleHRuA2FlbQIxMABwZG9mAnNydGMGYXBwX2lkDzU2NzA2NzM0MzM1MjQyNwABpyEhomQpVDiQ5gFWZukmlXUHmYWtbhV7So-JgKIkZCFzjSfqk7mJNpe7Cl8R_aem_eRsj3Ee2fvtuK2uKbvPLBA)

51. What Is an LLM Wiki, and Why Are People Paying Attention to It?,
    [<u>https://medium.com/@aristojeff/what-is-an-llm-wiki-and-why-are-people-paying-attention-to-it-b7e10617967d</u>](https://medium.com/@aristojeff/what-is-an-llm-wiki-and-why-are-people-paying-attention-to-it-b7e10617967d)

52. LLM wiki - OpenKnowledge,
    [<u>https://openknowledge.ai/docs/workflows/karpathy-llm-wiki</u>](https://openknowledge.ai/docs/workflows/karpathy-llm-wiki)

53. [<u>https://sharedbrain.fyi/llms-full.txt</u>](https://sharedbrain.fyi/llms-full.txt)

54. Specification v0.3 - mdbase,
    [<u>https://mdbase.dev/spec/</u>](https://mdbase.dev/spec/)

55. mdbase-dev - Typed Markdown Collections Specification - GitHub,
    [<u>https://github.com/mdbase-dev/mdbase-spec</u>](https://github.com/mdbase-dev/mdbase-spec)

56. basic-memory.md - GitHub,
    [<u>https://github.com/zby/commonplace/blob/main/kb/agent-memory-systems/reviews/basic-memory.md</u>](https://github.com/zby/commonplace/blob/main/kb/agent-memory-systems/reviews/basic-memory.md)

57. ai-memory/docs/research-basic-memory.md at main - GitHub,
    [<u>https://github.com/akitaonrails/ai-memory/blob/main/docs/research-basic-memory.md</u>](https://github.com/akitaonrails/ai-memory/blob/main/docs/research-basic-memory.md)

58. TypeScript implementation of the mdbase specification - GitHub,
    [<u>https://github.com/callumalpass/mdbase</u>](https://github.com/callumalpass/mdbase)

59. basic-memory/AGENTS.md at main · basicmachines-co ... - GitHub,
    [<u>https://github.com/basicmachines-co/basic-memory/blob/main/AGENTS.md</u>](https://github.com/basicmachines-co/basic-memory/blob/main/AGENTS.md)

60. Scale OKF bundles across an organization with Knowledge Catalog,
    [<u>https://cloud.google.com/blog/products/data-analytics/scale-okf-bundles-across-an-organization-with-knowledge-catalog</u>](https://cloud.google.com/blog/products/data-analytics/scale-okf-bundles-across-an-organization-with-knowledge-catalog)

61. Obsidian Bases: The Complete Guide to Native Database Views,
    [<u>https://obsidianmate.com/article/obsidian-bases-complete-guide</u>](https://obsidianmate.com/article/obsidian-bases-complete-guide)

62. Markdown Linters Comparison - mdsmith,
    [<u>https://mdsmith.dev/background/markdown-linters/</u>](https://mdsmith.dev/background/markdown-linters/)

63. [<u>https://hernanhuwyler.wordpress.com/2026/12/05/ontology-in-ai-enterprise-platforms-and-open-specifications/</u>](https://hernanhuwyler.wordpress.com/2026/12/05/ontology-in-ai-enterprise-platforms-and-open-specifications/)

64. Obsidian MCP Integrations Review: Pros, Cons, and Sync Pitfalls,
    [<u>https://sharedbrain.fyi/articles/review-obsidian-mcp</u>](https://sharedbrain.fyi/articles/review-obsidian-mcp)

65. Wikilinks vs Markdown Links: Portability Trade-offs - Carets,
    [<u>https://carets.app/articles/wikilinks-vs-markdown-links-portability</u>](https://carets.app/articles/wikilinks-vs-markdown-links-portability)

66. What Is a Knowledge Graph for AI Agents? How Relationship,
    [<u>https://www.mindstudio.ai/blog/what-is-knowledge-graph-ai-agents</u>](https://www.mindstudio.ai/blog/what-is-knowledge-graph-ai-agents)

67. What Karpathy's LLM Wiki Is Missing (And How to Fix It),
    [<u>https://dev.to/penfieldlabs/what-karpathys-llm-wiki-is-missing-and-how-to-fix-it-1988</u>](https://dev.to/penfieldlabs/what-karpathys-llm-wiki-is-missing-and-how-to-fix-it-1988)

68. Building out your Knowledge Graph in Markdown - James Croft,
    [<u>https://www.jamescroft.co.uk/building-out-your-knowledge-graph-in-markdown/</u>](https://www.jamescroft.co.uk/building-out-your-knowledge-graph-in-markdown/)

69. Vault knowledge base + AI agent: 7 design decisions for the long
    run,
    [<u>https://www.blog-des-telecoms.com/en/blog/vault-knowledge-base-7-decisions/</u>](https://www.blog-des-telecoms.com/en/blog/vault-knowledge-base-7-decisions/)

70. Using AI to build a note vault in ObsidianMD - Reddit,
    [<u>https://www.reddit.com/r/ObsidianMD/comments/1s8k1sf/we_used_ai_to_build_a_1150_note_vault_with_4700/</u>](https://www.reddit.com/r/ObsidianMD/comments/1s8k1sf/we_used_ai_to_build_a_1150_note_vault_with_4700/)

71. [<u>https://medium.com/@senol.isci/build-an-llm-wiki-for-your-ai-agents-b993af38d7c4</u>](https://medium.com/@senol.isci/build-an-llm-wiki-for-your-ai-agents-b993af38d7c4)

72. MemVector Knowledge Engine - Obsidian Plugin,
    [<u>https://community.obsidian.md/plugins/memvector-knowledge-engine</u>](https://community.obsidian.md/plugins/memvector-knowledge-engine)

73. Independent implementation of “Retrieval as Reasoning” (LLM-Wiki),
    [<u>https://github.com/detpecca/LLM-Wiki</u>](https://github.com/detpecca/LLM-Wiki)

74. Entity Resolution for Knowledge Graphs Built by an LLM - HelixDB,
    [<u>https://www.helix-db.com/content/guides/entity-resolution-for-knowledge-graphs-built-by-an-llm</u>](https://www.helix-db.com/content/guides/entity-resolution-for-knowledge-graphs-built-by-an-llm)

75. Your LLM Wiki Will Collapse. Here's What's Missing. - GitHub Gist,
    [<u>https://gist.github.com/V-interactions/a0d2a62c1b16d1fecf1bd81e8f611fba</u>](https://gist.github.com/V-interactions/a0d2a62c1b16d1fecf1bd81e8f611fba)

76. Memory Consolidation - Encyclopedia of Agentic Coding Patterns,
    [<u>https://aipatternbook.com/memory-consolidation</u>](https://aipatternbook.com/memory-consolidation)

77. Sleep-time Compute - Letta,
    [<u>https://www.letta.com/blog/sleep-time-compute/</u>](https://www.letta.com/blog/sleep-time-compute/)

78. Sleep-time Compute: Beyond Inference Scaling at Test-time - arXiv,
    [<u>https://arxiv.org/html/2504.13171v1</u>](https://arxiv.org/html/2504.13171v1)

79. Sleep-Time Compute - PromptHub,
    [<u>https://www.prompthub.us/blog/sleep-time-compute</u>](https://www.prompthub.us/blog/sleep-time-compute)

80. Field Notes · 29 Oct 2026 - Mayank Saini,
    [<u>https://mayanksaini.dev/reading/2026-10-29/</u>](https://mayanksaini.dev/reading/2026-10-29/)

81. Self-Evolving Agent-Native Retrieval via LLM-Wiki - arXiv,
    [<u>https://arxiv.org/pdf/2605.25480</u>](https://arxiv.org/pdf/2605.25480)

82. WikiLoop: Jointly Learning to Build and Navigate Agent-Native Wikis,
    [<u>https://arxiv.org/pdf/2607.26604</u>](https://arxiv.org/pdf/2607.26604)

83. \[PDF\] Retrieval as Reasoning: Self-Evolving Agent-Native
    Retrieval,
    [<u>https://www.semanticscholar.org/paper/Retrieval-as-Reasoning%3A-Self-Evolving-Agent-Native-Ming-Li/62839086ba2071c4b117a5bf8fd104daa536c262</u>](https://www.semanticscholar.org/paper/Retrieval-as-Reasoning%3A-Self-Evolving-Agent-Native-Ming-Li/62839086ba2071c4b117a5bf8fd104daa536c262)

84. Vector RAG vs LLM-Compiled Wiki: A Preregistered Comparison on,
    [<u>https://arxiv.org/html/2605.18490v1</u>](https://arxiv.org/html/2605.18490v1)

85. Progressive Disclosure for LLM-Maintained Wiki Knowledge Bases,
    [<u>https://arxiv.org/abs/2607.04576</u>](https://arxiv.org/abs/2607.04576)

86. Progressive Disclosure for LLM-Maintained Wiki Knowledge Bases,
    [<u>https://arxiv.org/pdf/2607.04576</u>](https://arxiv.org/pdf/2607.04576)

87. Context Engineering Research: 2026 Papers and Benchmarks,
    [<u>https://www.iwoszapar.com/p/context-engineering-research-2026</u>](https://www.iwoszapar.com/p/context-engineering-research-2026)

88. AGENTS.md: Best Practice or Expensive Myth? - Karan Bhalodiya,
    [<u>https://karanftd.com/blog/agents-md-best-practice-or-myth/</u>](https://karanftd.com/blog/agents-md-best-practice-or-myth/)

89. Context Engineering Papers: What 20+ Studies Actually Say,
    [<u>https://www.iwoszapar.com/p/agents-md-do-context-files-help</u>](https://www.iwoszapar.com/p/agents-md-do-context-files-help)

90. On the Impact of AGENTS.md Files on the Efficiency of AI Coding,
    [<u>https://arxiv.org/html/2601.20404v1</u>](https://arxiv.org/html/2601.20404v1)

91. On the Impact of AGENTS.md Files on the Efficiency of AI Coding,
    [<u>https://www.researchgate.net/publication/400178183_On_the_Impact_of_AGENTSmd_Files_on_the_Efficiency_of_AI_Coding_Agents</u>](https://www.researchgate.net/publication/400178183_On_the_Impact_of_AGENTSmd_Files_on_the_Efficiency_of_AI_Coding_Agents)

92. On the Impact of AGENTS.md Files on the Efficiency of AI Coding,
    [<u>https://arxiv.org/pdf/2601.20404</u>](https://arxiv.org/pdf/2601.20404)

93. Context Engineering: Why Less Context Makes Better Agents,
    [<u>https://www.infralovers.com/blog/2026-03-19-context-engineering-weniger-kontext/</u>](https://www.infralovers.com/blog/2026-03-19-context-engineering-weniger-kontext/)

94. The research is in: your AGENTS.md is probably too long,
    [<u>https://developer.upsun.com/posts/ai/agents-md-less-is-more</u>](https://developer.upsun.com/posts/ai/agents-md-less-is-more)

95. Self-Evolving Agent-Native Retrieval via LLM-Wiki - ResearchGate,
    [<u>https://www.researchgate.net/publication/405263981_Retrieval_as_Reasoning_Self-Evolving_Agent-Native_Retrieval_via_LLM-Wiki</u>](https://www.researchgate.net/publication/405263981_Retrieval_as_Reasoning_Self-Evolving_Agent-Native_Retrieval_via_LLM-Wiki)

96. Zep vs Mem0 vs Postgres: Buy the Memory Store Last,
    [<u>https://www.beri.net/article/zep-vs-mem0-vs-postgres-agent-memory-store-buy-last-2026</u>](https://www.beri.net/article/zep-vs-mem0-vs-postgres-agent-memory-store-buy-last-2026)

97. Mem0 Says 94.4. A Research Paper Says 49. Who's Right?,
    [<u>https://dev.to/lcanady/mem0-says-944-a-research-paper-says-49-whos-right-53hc</u>](https://dev.to/lcanady/mem0-says-944-a-research-paper-says-49-whos-right-53hc)

98. Letta Memory vs Files: What 74% Proves \| Orange Tomato,
    [<u>https://orange-tomato.com/articles/letta-persistent-agents-memory/</u>](https://orange-tomato.com/articles/letta-persistent-agents-memory/)

99. Is Mem0 Really SOTA in Agent Memory? \| Zep Blog,
    [<u>https://www.getzep.com/blog/lies-damn-lies-statistics-is-mem0-really-sota-in-agent-memory/</u>](https://www.getzep.com/blog/lies-damn-lies-statistics-is-mem0-really-sota-in-agent-memory/)

100. Revisiting Zep's 84% LoCoMo Claim: Corrected Evaluation & 58.44,
     [<u>https://github.com/getzep/zep-papers/issues/5</u>](https://github.com/getzep/zep-papers/issues/5)

101. A Cost-Performance Analysis of Fact-Based Memory vs. Long ... -
     arXiv,
     [<u>https://arxiv.org/abs/2603.04814</u>](https://arxiv.org/abs/2603.04814)

102. Hindsight vs Mem0: AI Agent Memory Compared (2026) - Vectorize,
     [<u>https://vectorize.io/articles/hindsight-vs-mem0</u>](https://vectorize.io/articles/hindsight-vs-mem0)

103. Evaluating Memanto on DolphinBench for AI Agents - arXiv,
     [<u>https://arxiv.org/html/2611.28231v1</u>](https://arxiv.org/html/2611.28231v1)

104. Who wins depends on who judges: re-grading published LoCoMo,
     [<u>https://vbcherepanov.com/papers/who-wins-depends-on-who-judges.pdf</u>](https://vbcherepanov.com/papers/who-wins-depends-on-who-judges.pdf)

105. Proposal: A Real Benchmark for Long-Term AI Memory Systems,
     [<u>https://dev.to/penfieldlabs/proposal-a-real-benchmark-for-long-term-ai-memory-systems-57p5</u>](https://dev.to/penfieldlabs/proposal-a-real-benchmark-for-long-term-ai-memory-systems-57p5)

106. Agent Memory Benchmark Guide: LoCoMo, LongMemEval, BEAM,
     [<u>https://www.cognee.ai/agent-memory-evaluation-datasets-benchmarks</u>](https://www.cognee.ai/agent-memory-evaluation-datasets-benchmarks)

107. Zep vs Mem0: Which AI Memory Layer Should You Choose?,
     [<u>https://mem0.ai/library/agent-memory/zep-vs-mem0-which-ai-memory-layer-should-you-choose</u>](https://mem0.ai/library/agent-memory/zep-vs-mem0-which-ai-memory-layer-should-you-choose)

108. HaluMem: Evaluating Hallucinations in Memory Systems of Agents,
     [<u>https://arxiv.org/html/2511.03506v3</u>](https://arxiv.org/html/2511.03506v3)

109. HaluMem: Evaluating Hallucinations in Memory Systems of Agents,
     [<u>https://aclanthology.org/2026.emnlp-main.220.pdf</u>](https://aclanthology.org/2026.emnlp-main.220.pdf)

110. HaluMem: Evaluating Hallucinations in Memory Systems of Agents,
     [<u>https://huggingface.co/papers/2511.03506</u>](https://huggingface.co/papers/2511.03506)

111. Memanto: Typed Semantic Memory with Information-Theoretic,
     [<u>https://arxiv.org/html/2604.22085v1</u>](https://arxiv.org/html/2604.22085v1)

112. Memanto: Typed Semantic Memory with Information-Theoretic,
     [<u>https://www.alphaxiv.org/abs/2604.22085</u>](https://www.alphaxiv.org/abs/2604.22085)

113. GitHub - moorcheh-ai/memanto: Memory that AI Agents Love!,
     [<u>https://github.com/moorcheh-ai/memanto</u>](https://github.com/moorcheh-ai/memanto)

114. AI Memory Benchmarks: LoCoMo vs. LongMemEval vs. BEAM - Mem0,
     [<u>https://mem0.ai/library/agent-memory/ai-memory-benchmarks-in-2026</u>](https://mem0.ai/library/agent-memory/ai-memory-benchmarks-in-2026)

115. Best Obsidian MCP Server: 4 Compared + Setup (2026) - ContextBolt,
     [<u>https://contextbolt.com/blog/obsidian-mcp-claude/</u>](https://contextbolt.com/blog/obsidian-mcp-claude/)

116. Scale Karpathy's LLM wiki with a lightweight graph - Neo4j,
     [<u>https://neo4j.com/blog/agentic-ai/scaling-karpathy-llm-wiki-graph/</u>](https://neo4j.com/blog/agentic-ai/scaling-karpathy-llm-wiki-graph/)

117. Best Obsidian MCP, Skills & AI Plugins for Claude (2026),
     [<u>https://agentskillshub.top/best/obsidian-second-brain/</u>](https://agentskillshub.top/best/obsidian-second-brain/)

118. The Complete Guide to the Obsidian CLI - Everything You Can Do,
     [<u>https://www.dsebastien.net/the-complete-guide-to-the-obsidian-cli-everything-you-can-do-from-the-terminal/</u>](https://www.dsebastien.net/the-complete-guide-to-the-obsidian-cli-everything-you-can-do-from-the-terminal/)

119. Seekstone - Awesome MCP Servers,
     [<u>https://mcpservers.org/servers/shaqmughal/seekstone</u>](https://mcpservers.org/servers/shaqmughal/seekstone)

120. Obsidian CLI - Obsidian Help,
     [<u>https://obsidian.md/help/cli</u>](https://obsidian.md/help/cli)

121. Obsidian Memory for AI Agents: A Vault Claude Code Can Use,
     [<u>https://medium.com/@theo-james/obsidian-memory-for-ai-agents-a-vault-claude-code-can-use-71141ba3bf64</u>](https://medium.com/@theo-james/obsidian-memory-for-ai-agents-a-vault-claude-code-can-use-71141ba3bf64)

122. Introduction to Bases - Obsidian Help,
     [<u>https://obsidian.md/help/bases</u>](https://obsidian.md/help/bases)

123. How I Turned 20,000 Notes Into Live Dashboards With Obsidian,
     [<u>https://www.dsebastien.net/how-i-turned-20-000-notes-into-live-dashboards-with-obsidian-bases/</u>](https://www.dsebastien.net/how-i-turned-20-000-notes-into-live-dashboards-with-obsidian-bases/)

124. Obsidian Bases Plugin vs Dataview (2027): Which to Use? - Locul,
     [<u>https://locul.ai/blog/obsidian-bases-plugin</u>](https://locul.ai/blog/obsidian-bases-plugin)

125. Local Hybrid Search: Retrieval Without a RAG Pipeline -
     Infralovers,
     [<u>https://www.infralovers.com/blog/2026-07-28-local-knowledge-layer-instead-of-rag/</u>](https://www.infralovers.com/blog/2026-07-28-local-knowledge-layer-instead-of-rag/)

126. GitHub - tobi/qmd: mini cli search engine for your docs, knowledge,
     [<u>https://github.com/tobi/qmd</u>](https://github.com/tobi/qmd)

127. qmd - AI Skill Market,
     [<u>https://aiskill.market/skills/qmd-1</u>](https://aiskill.market/skills/qmd-1)

128. ehc-io/qmd: Query Markdown - MCP server for hybrid ... - GitHub,
     [<u>https://github.com/ehc-io/qmd</u>](https://github.com/ehc-io/qmd)

129. basicmachines-co/basic-memory: AI conversations that ... - GitHub,
     [<u>https://github.com/basicmachines-co/basic-memory</u>](https://github.com/basicmachines-co/basic-memory)

130. Graphiti & Zep Tutorial: Bi-Temporal AI Agent Memory,
     [<u>https://aiagentskit.com/blog/zep-graphiti-temporal-knowledge-graph-tutorial/</u>](https://aiagentskit.com/blog/zep-graphiti-temporal-knowledge-graph-tutorial/)

131. terminusdb/README.md at main - GitHub,
     [<u>https://github.com/terminusdb/terminusdb/blob/main/README.md</u>](https://github.com/terminusdb/terminusdb/blob/main/README.md)

132. Knowledge Graph for AI Agents — Branch, Diff and Merge,
     [<u>https://terminusdb.com/docs/knowledge-graph-for-ai-agents/</u>](https://terminusdb.com/docs/knowledge-graph-for-ai-agents/)

133. Agent Memory in 2026: Mem0 vs Zep vs Letta vs LangMem,
     [<u>https://maidul-haque.vercel.app/blog/agent-memory-architectures-2026/</u>](https://maidul-haque.vercel.app/blog/agent-memory-architectures-2026/)

134. Knowledge Graph Tools Compared: Features, Pricing, and Use Cases,
     [<u>https://atlan.com/know/ai-agent/knowledge-graph/knowledge-graph-tools-compared/</u>](https://atlan.com/know/ai-agent/knowledge-graph/knowledge-graph-tools-compared/)

135. RDF triple stores vs. property graphs: What's the difference? -
     Neo4j,
     [<u>https://neo4j.com/blog/knowledge-graph/rdf-vs-property-graphs-knowledge-graphs/</u>](https://neo4j.com/blog/knowledge-graph/rdf-vs-property-graphs-knowledge-graphs/)

136. Why Does CLAUDE.md Keep Growing? Catastrophic Remembering,
     [<u>https://arxiv.org/abs/2608.11095</u>](https://arxiv.org/abs/2608.11095)

137. GitHub - vladzima/prompt-comments: Agent Skill,
     [<u>https://github.com/vladzima/prompt-comments</u>](https://github.com/vladzima/prompt-comments)

138. Git Worktrees Changed How I Run Parallel AI Agents,
     [<u>https://dev.to/battyterm/git-worktrees-changed-how-i-run-parallel-ai-agents-39pm</u>](https://dev.to/battyterm/git-worktrees-changed-how-i-run-parallel-ai-agents-39pm)

139. Letta's Context Repositories: Git-based Memory for Coding Agents,
     [<u>https://snowan.gitbook.io/study-notes/ai-blogs/letta-context-repositories</u>](https://snowan.gitbook.io/study-notes/ai-blogs/letta-context-repositories)

140. AI Memory Security: Best Practices and Implementation - Mem0,
     [<u>https://mem0.ai/library/ai-agent-security/ai-memory-security-best-practices</u>](https://mem0.ai/library/ai-agent-security/ai-memory-security-best-practices)

141. What Is a Memory Injection Attack (MINJA)? (2026) - Future AGI,
     [<u>https://futureagi.com/glossary/memory-injection-attack-minja/</u>](https://futureagi.com/glossary/memory-injection-attack-minja/)

142. Memory Poisoning Attack and Defense on Memory Based LLM-Agents,
     [<u>https://arxiv.org/html/2601.05504v1</u>](https://arxiv.org/html/2601.05504v1)

143. \[Literature Review\] A Practical Memory Injection Attack against
     LLM,
     [<u>https://www.themoonlight.io/en/review/a-practical-memory-injection-attack-against-llm-agents</u>](https://www.themoonlight.io/en/review/a-practical-memory-injection-attack-against-llm-agents)

144. A Practical Memory Injection Attack against LLM Agents - alphaXiv,
     [<u>https://alphaxiv.org/abs/2503.03704v2</u>](https://alphaxiv.org/abs/2503.03704v2)

145. A Proactive Defense Framework for LLM-Based Agent Memory - arXiv,
     [<u>https://arxiv.org/abs/2510.02373</u>](https://arxiv.org/abs/2510.02373)

146. A Proactive Defense Framework For LLM-Based Agent Memory,
     [<u>https://icml.cc/virtual/2026/poster/61006</u>](https://icml.cc/virtual/2026/poster/61006)

147. lychee/docs/PRE_COMMIT.md at master - GitHub,
     [<u>https://github.com/lycheeverse/lychee/blob/master/docs/PRE_COMMIT.md</u>](https://github.com/lycheeverse/lychee/blob/master/docs/PRE_COMMIT.md)

148. pre-commit Usage - check-jsonschema 0.39.0 documentation,
     [<u>https://check-jsonschema.readthedocs.io/en/latest/precommit_usage.html</u>](https://check-jsonschema.readthedocs.io/en/latest/precommit_usage.html)

149. Supported hooks - pre-commit,
     [<u>https://pre-commit.com/hooks.html</u>](https://pre-commit.com/hooks.html)

150. run AI agents in GitHub Actions with a Markdown file - Flavio
     Copes,
     [<u>https://flaviocopes.com/github-agentic-workflows/</u>](https://flaviocopes.com/github-agentic-workflows/)

151. A Proactive Defense Framework for LLM-based Agent Memory - arXiv,
     [<u>https://arxiv.org/html/2510.02373v1</u>](https://arxiv.org/html/2510.02373v1)

152. A Proactive Defense Framework For LLM-Based Agent Memory,
     [<u>https://openreview.net/forum?id=udqe7UZUZ6</u>](https://openreview.net/forum?id=udqe7UZUZ6)

153. A Proactive Defense Framework for LLM-Based Agent Memory,
     [<u>https://www.semanticscholar.org/paper/A-MemGuard%3A-A-Proactive-Defense-Framework-for-Agent-Wei-Yang/daaa1833c3dd75797c2934c15a188aad43df2900</u>](https://www.semanticscholar.org/paper/A-MemGuard%3A-A-Proactive-Defense-Framework-for-Agent-Wei-Yang/daaa1833c3dd75797c2934c15a188aad43df2900)
