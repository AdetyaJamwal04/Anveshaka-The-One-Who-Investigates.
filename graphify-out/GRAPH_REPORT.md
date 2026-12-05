# Graph Report - Anveshaka  (2026-12-05)

## Corpus Check
- Corpus is ~25,762 words - fits in a single context window. You may not need a graph.

## Summary
- 605 nodes · 1128 edges · 39 communities (24 shown, 15 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 95 edges (avg confidence: 0.89)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Frontend Pages & UI
- Evidence Extraction Agent
- Frontend Build & Lint Config
- Knowledge Store & Reflection
- Search Execution & Authority
- Ponytail Agent Skills
- Project Documentation & Architecture
- Search Query Generation
- FastAPI REST Endpoints
- SQLite Dossier Persistence
- Backend API & Utils Tests
- Frontend TypeScript Config
- Frontend Theme & Layout
- Sample Creatine Research Report
- Dossier Store Abstract Interface
- Architecture Diagram Overview
- URL Deduplication & Tests
- Report Synthesizer & Tests
- Backend Config & CLI Runner
- Firebase App Hosting Config
- HTML2PDF Type Declarations
- Backend SSE Research Stream
- Frontend SSE Stream Proxy
- Throttled Gemini LLM Client
- Globe SVG Icon
- File SVG Icon
- Vercel SVG Logo
- Window SVG Icon
- Frontend Agent Guidance
- PostCSS Tailwind Config
- Next.js SVG Logo
- Python Project Manifest

## God Nodes (most connected - your core abstractions)
1. `KnowledgeStore` - 39 edges
2. `SubQuestion` - 21 edges
3. `ResearchRecord` - 18 edges
4. `SearchQuery` - 17 edges
5. `ResearchState` - 16 edges
6. `compilerOptions` - 16 edges
7. `_is_low_quality_content()` - 14 edges
8. `SearchResult` - 14 edges
9. `SQLiteDossierStore` - 13 edges
10. `_make_sub_questions()` - 13 edges

## Surprising Connections (you probably didn't know these)
- `Next.js 15` --semantically_similar_to--> `Next.js 15 Frontend`  [INFERRED] [semantically similar]
  frontend/README.md → README.md
- `Firebase App Hosting` --semantically_similar_to--> `Firebase App Hosting Deployment`  [INFERRED] [semantically similar]
  frontend/README.md → README.md
- `Heartbeat-Resilient SSE Streaming` --semantically_similar_to--> `Resilient SSE Streaming`  [INFERRED] [semantically similar]
  frontend/README.md → README.md
- `Live Pipeline Tracker` --shares_data_with--> `FastAPI Backend`  [EXTRACTED]
  frontend/README.md → README.md
- `Server-Side API Proxy` --calls--> `FastAPI Backend`  [EXTRACTED]
  frontend/README.md → README.md

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Anveshaka 8-Stage Research Pipeline** — readme_query_synthesizer, readme_subquestion_generator, readme_search_query_generator, readme_search_executor, readme_evidence_extractor, readme_knowledge_store, readme_reflection_agent, readme_report_synthesizer [EXTRACTED 1.00]
- **Anveshaka Production Web Architecture** — frontend_readme_anveshaka_frontend, frontend_readme_server_side_proxy, readme_fastapi_backend, readme_langgraph, readme_google_gemini, readme_tavily_api [INFERRED 0.85]
- **Creatine Phosphagen Energy Mechanism** — examples_sample_report_creatine_supplementation_creatine_supplementation, examples_sample_report_creatine_supplementation_phosphocreatine, examples_sample_report_creatine_supplementation_creatine_kinase, examples_sample_report_creatine_supplementation_atp_regeneration, examples_sample_report_creatine_supplementation_phosphagen_system [EXTRACTED 1.00]

## Communities (39 total, 15 thin omitted)

### Community 0 - "Frontend Pages & UI"
Cohesion: 0.07
Nodes (54): LandingPage(), loadRecent(), HeadingEntry, ReportViewerPage(), fetchReport(), ReportsArchivePage(), CURATED_RESEARCH_TOPICS, INITIAL_STAGES (+46 more)

### Community 1 - "Evidence Extraction Agent"
Cohesion: 0.08
Nodes (29): _build_sources_block(), _call_llm_for_evidence_extraction(), EvidenceBatch, extract_evidence(), _extract_for_sq(), _RawEvidence, synthesize_query(), _test() (+21 more)

### Community 2 - "Frontend Build & Lint Config"
Cohesion: 0.05
Nodes (46): eslintConfig, react-dom@19.2.8, devDependencies, eslint@^9, eslint-config-next@16.3.4, jest@^30.5.1, jest-environment-jsdom@^30.5.1, msw@^2.15.0 (+38 more)

### Community 3 - "Knowledge Store & Reflection"
Cohesion: 0.11
Nodes (10): KnowledgeStore, _build_coverage_block(), _build_evidence_block(), Evidence, _make_evidence(), _make_query(), _make_sub_questions(), TestKnowledgeStoreAccessors (+2 more)

### Community 4 - "Search Execution & Authority"
Cohesion: 0.07
Nodes (10): _canonicalize_url(), _compute_authority_score(), execute_and_clean_searches(), fetch_and_process(), _execute_ddg_fallback(), _execute_single_query(), _is_low_quality_content(), SearchQuery (+2 more)

### Community 5 - "Ponytail Agent Skills"
Cohesion: 0.08
Nodes (29): Over-Engineering Hunt Targets, Audit Output Format, ponytail-audit, Audit Finding Tags (delete, stdlib, native, yagni, shrink), ponytail: Shortcut Comment Convention, Ponytail Debt Ledger, no-trigger Rot Risk Flag, ponytail-debt (+21 more)

### Community 6 - "Project Documentation & Architecture"
Cohesion: 0.07
Nodes (27): Anveshaka Frontend, Dossier Viewer, Firebase App Hosting, Live Pipeline Tracker, Next.js 15, React 19, Tailwind CSS, TypeScript (+19 more)

### Community 7 - "Search Query Generation"
Cohesion: 0.14
Nodes (10): _build_sub_questions_block(), _call_llm_for_search_queries(), _coverage_check_and_fill(), generate_search_queries(), _RawSearchQuery, SearchQueryBatch, SubQuestion, _make_raw_query() (+2 more)

### Community 8 - "FastAPI REST Endpoints"
Cohesion: 0.13
Nodes (12): get_report(), global_exception_handler(), health(), list_reports(), liveness(), readiness(), ReportSummary, ResearchRequest (+4 more)

### Community 9 - "SQLite Dossier Persistence"
Cohesion: 0.18
Nodes (7): ResearchRecord, SQLiteDossierStore, _read(), _list(), temp_store(), test_list_and_delete_dossiers(), test_save_and_get_dossier()

### Community 10 - "Backend API & Utils Tests"
Cohesion: 0.12
Nodes (3): client(), TestSlugifyTopic, slugify_topic()

### Community 11 - "Frontend TypeScript Config"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 12 - "Frontend Theme & Layout"
Cohesion: 0.15
Nodes (13): geistMono, geistSans, metadata, newsreader, RootLayout(), viewport, Theme, ThemeContext (+5 more)

### Community 13 - "Sample Creatine Research Report"
Cohesion: 0.12
Nodes (14): Cognitive and Mood Benefits, Creatine Kinase, Effects of Creatine Supplementation Report, Creatine Supplementation, Female Physiology Response to Creatine, ISSN Position Stand: Creatine Supplementation and Exercise (PMC1319235), Menstrual Cycle Considerations, Phosphagen System (+6 more)

### Community 15 - "Architecture Diagram Overview"
Cohesion: 0.23
Nodes (14): Cited Markdown Report, Anveshaka Architecture Diagram, Evidence Extractor, Gemini, Knowledge Store, LangGraph, Query Synthesizer, Reflection Agent (+6 more)

### Community 16 - "URL Deduplication & Tests"
Cohesion: 0.30
Nodes (3): _dedupe_by_url(), _make_result(), TestDedupeByUrl

### Community 17 - "Report Synthesizer & Tests"
Cohesion: 0.33
Nodes (5): _extract_text_content(), test_extract_text_content_list_of_dicts(), test_extract_text_content_list_of_strings(), test_extract_text_content_mixed(), test_extract_text_content_string()

### Community 19 - "Firebase App Hosting Config"
Cohesion: 0.29
Nodes (6): env, availability, value, variable, runConfig, minInstances

### Community 20 - "HTML2PDF Type Declarations"
Cohesion: 0.29
Nodes (3): html2pdf.js, Html2PdfInstance, Html2PdfOptions

### Community 22 - "Frontend SSE Stream Proxy"
Cohesion: 0.50
Nodes (4): dynamic, GET(), maxDuration, sseError()

### Community 24 - "Globe SVG Icon"
Cohesion: 0.67
Nodes (4): Clip Path a (16x16), Wireframe Globe UI Icon, Globe SVG Icon (16x16), Globe Grid Vector Path (#666)

### Community 25 - "File SVG Icon"
Cohesion: 0.67
Nodes (3): Document Page with Folded Corner and Text Lines, File Icon SVG, 16x16 Monochrome Vector Icon (#666)

### Community 26 - "Vercel SVG Logo"
Cohesion: 0.67
Nodes (3): Vercel Brand Logomark, Vercel Logo SVG (1155x1000), White Triangle Vector Path (#fff)

### Community 27 - "Window SVG Icon"
Cohesion: 1.00
Nodes (3): Rounded Window Frame (16x16 SVG Path, #666), Three Window Control Dots, Window UI Icon (window.svg)

## Knowledge Gaps
- **42 isolated node(s):** `anveshaka`, `Query Synthesizer`, `Report Synthesizer`, `Streamlit Prototype UI`, `SQLite Persistence` (+37 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 229 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **15 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `KnowledgeStore` connect `Knowledge Store & Reflection` to `Evidence Extraction Agent`, `Search Execution & Authority`, `Search Query Generation`?**
  _High betweenness centrality (0.045) - this node is a cross-community bridge._
- **Are the 11 inferred relationships involving `KnowledgeStore` (e.g. with `Evidence` and `SearchQuery`) actually correct?**
  _`KnowledgeStore` has 11 INFERRED edges - model-reasoned connections that need verification._
- **What connects `anveshaka`, `Query Synthesizer`, `Report Synthesizer` to the rest of the system?**
  _42 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Frontend Pages & UI` be split into smaller, more focused modules?**
  _Cohesion score 0.06666666666666667 - nodes in this community are weakly interconnected._
- **Why does `ResearchRecord` connect `SQLite Dossier Persistence` to `Evidence Extraction Agent`, `Dossier Store Abstract Interface`?**
  _High betweenness centrality (0.024) - this node is a cross-community bridge._
- **Are the 7 inferred relationships involving `SubQuestion` (e.g. with `extract_evidence()` and `KnowledgeStore`) actually correct?**
  _`SubQuestion` has 7 INFERRED edges - model-reasoned connections that need verification._
- **Should `Evidence Extraction Agent` be split into smaller, more focused modules?**
  _Cohesion score 0.08038075092543628 - nodes in this community are weakly interconnected._