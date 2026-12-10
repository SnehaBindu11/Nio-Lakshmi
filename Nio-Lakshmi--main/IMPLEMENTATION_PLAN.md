# IMPLEMENTATION_PLAN.md
# NIO LAKSHMI — CONTROLLED DEVELOPMENT ROADMAP
# VERSION: MVP 1.0

## 1. PURPOSE

This document defines the exact development sequence for Nio Lakshmi MVP 1.0.

It must be followed together with:
- CLAUDE.md
- PROJECT_SPEC.md

Do not skip phases.

Do not combine phases simply to save time.

Do not begin a new phase until the previous phase has passed its acceptance criteria and the user has approved progression.

The goal is a working, testable application, not merely a collection of generated source files.

---

# 2. IMPLEMENTATION PRINCIPLES

## 2.1 Development approach

Use incremental implementation.

Build and test the smallest complete working component before adding the next component.

Keep the project runnable at each major milestone.

Do not write the entire application in one operation.

## 2.2 Approval gates

At the beginning of every phase:

1. Read the relevant section of PROJECT_SPEC.md.
2. Read the relevant tasks in this document.
3. Inspect existing implementation.
4. Explain the work.
5. Identify files to be created or modified.
6. Identify required dependencies and external credentials.
7. Wait for approval if the phase requires an architectural decision or missing user input.

At the end of every phase:

1. Execute the required tests.
2. Report actual results.
3. Fix implementation errors.
4. Verify the acceptance criteria.
5. Update documentation.
6. Update the progress tracker.
7. Stop and request approval for the next phase.

## 2.3 Completion status

Use only these status values:

- NOT STARTED
- IN PROGRESS
- BLOCKED
- IMPLEMENTED — TESTS PENDING
- COMPLETED — VERIFIED

Never mark a phase COMPLETED — VERIFIED without evidence.

---

# 3. DEVELOPMENT PHASES

## PHASE 0 — PROJECT REVIEW AND DEVELOPMENT ENVIRONMENT

### Objective

Prepare the local development environment and verify the required tools before building application functionality.

### Tasks

1. Inspect the project root.
2. Check whether Python is installed.
3. Check whether Node.js and npm are installed.
4. Check whether Git is available.
5. Check whether Docker is available.
6. Check the installed versions.
7. Identify missing prerequisites.
8. Explain how to install missing prerequisites.
9. Do not install or change system software without user approval.
10. Create the initial documentation structure if it does not already exist.
11. Verify that the project files are stored in the correct directory.

### Expected output

- Environment inspection report.
- List of missing prerequisites.
- Proposed local development commands.
- Initial project directory structure.

### Acceptance criteria

- The environment requirements are documented.
- No existing user files have been overwritten.
- The three project documents are available.
- The user understands how to proceed.

### Stop condition

Do not start application implementation until the user approves the environment preparation.

Status: NOT STARTED

---

## PHASE 1 — PROJECT FOUNDATION

### Objective

Create the frontend and backend foundations.

### Frontend tasks

1. Create the React application using Vite.
2. Configure TypeScript.
3. Configure Tailwind CSS using a version-compatible setup.
4. Create the frontend source structure.
5. Create a basic application entry point.
6. Create a minimal placeholder chatbot screen.
7. Configure development and production build scripts.
8. Confirm that the frontend can run independently.

### Backend tasks

1. Create a Python virtual environment.
2. Create the FastAPI application.
3. Configure Pydantic settings.
4. Create the application entry point.
5. Create the initial API router structure.
6. Implement GET /health.
7. Configure local development settings.
8. Create requirements.txt or the chosen Python dependency lock/configuration files.
9. Confirm that the backend starts independently.

### Project configuration tasks

Create:
- .gitignore
- .env.example
- README.md
- Docker configuration when needed by the implementation sequence.

Create separate configuration for frontend and backend.

Do not commit .env or credentials.

### Testing

Frontend:
- Start the development server.
- Verify the placeholder screen.
- Run the production build.

Backend:
- Start Uvicorn.
- Call GET /health.
- Verify the response.
- Run the backend tests.

### Acceptance criteria

- Frontend starts successfully.
- Backend starts successfully.
- Health endpoint responds successfully.
- No secret credentials are present in source control.
- Development commands are documented.

Status: NOT STARTED

---

## PHASE 2 — EXCEL INGESTION AND VALIDATION

### Objective

Build a reliable mechanism to read and validate the company's FAQ Excel file.

### Tasks

1. Implement Excel reading using Pandas and OpenPyXL.
2. Read the configurable FAQ file path.
3. Validate required columns:
   - FAQID
   - Query
   - Answer
4. Handle leading and trailing whitespace in column names.
5. Detect missing values.
6. Detect duplicate FAQIDs.
7. Detect empty queries and answers.
8. Report invalid row numbers.
9. Preserve the original FAQID.
10. Preserve original FAQ question text.
11. Preserve original FAQ answer content.
12. Produce a structured ingestion result.
13. Handle invalid files without silently replacing the existing index.
14. Create a command-line ingestion entry point.
15. Document how the Excel file is updated and re-ingested.

### Expected output

A reusable ingestion module.

Suggested location:

backend/app/ingestion/

A reusable command-line script.

Suggested location:

scripts/ingest_faq.py

The implementation may use a different internal file layout only if the logical separation is maintained.

### Testing

Create a small synthetic test Excel file.

Test:
- Valid input.
- Missing columns.
- Duplicate FAQIDs.
- Empty FAQID.
- Empty Query.
- Empty Answer.
- Invalid file format.
- Repeated ingestion.
- Updated FAQ records.

Do not use fabricated test FAQs as actual company knowledge.

### Acceptance criteria

- Valid FAQ records can be read.
- Invalid records are reported.
- Original answers are preserved.
- Duplicate identifiers are not silently accepted.
- Ingestion can be repeated.
- Existing valid data is protected against failed ingestion.

Status: NOT STARTED

---

## PHASE 3 — EMBEDDINGS AND CHROMADB

### Objective

Implement semantic FAQ retrieval.

### Tasks

1. Install and configure sentence-transformers.
2. Load sentence-transformers/all-MiniLM-L6-v2.
3. Verify the embedding dimension is 384.
4. Configure ChromaDB.
5. Create a persistent local collection.
6. Define a stable FAQ document ID based on FAQID.
7. Generate embeddings from FAQ Query text.
8. Store the original FAQID and associated question and answer.
9. Store or maintain metadata necessary to retrieve the original record.
10. Implement batch ingestion.
11. Implement duplicate-safe re-indexing.
12. Implement semantic search.
13. Retrieve up to 10 candidates.
14. Return candidate FAQ records and vector distance information.
15. Make the embedding model and ChromaDB configuration explicit.
16. Verify that ingestion and query operations use compatible embedding dimensions and preprocessing.

### Important restrictions

- Do not generate embeddings from the answer column unless an approved evaluation establishes a need.
- Do not replace MiniLM with another embedding model.
- Do not use an external embedding API.
- Do not replace ChromaDB with a dictionary or temporary in-memory store.
- Do not silently rebuild the collection on every chat request.

### Testing

- Embedding generation.
- Embedding dimensions.
- Initial ingestion.
- Persistent storage.
- Reloading an existing collection.
- Semantic search.
- Retrieval of original FAQ answers.
- Updated FAQ ingestion.
- Duplicate prevention.

### Acceptance criteria

- FAQ records are indexed successfully.
- The ChromaDB collection persists.
- Semantic retrieval returns the correct associated FAQ records in representative tests.
- Re-ingestion does not create unintended duplicates.
- Original answer content remains unchanged.

Status: NOT STARTED

---

## PHASE 4 — BM25 AND RECIPROCAL RANK FUSION

### Objective

Implement keyword retrieval and combine it with semantic retrieval.

### Tasks

1. Install rank-bm25.
2. Prepare the BM25 corpus using FAQ Query text.
3. Implement consistent text tokenisation and preprocessing.
4. Build the BM25 index during ingestion.
5. Preserve the association between corpus documents and FAQIDs.
6. Implement keyword retrieval.
7. Retrieve up to 10 candidates from BM25.
8. Combine semantic and keyword rankings using RRF.
9. Use RRF constant k = 60.
10. Deduplicate by FAQID.
11. Preserve original question and answer records.
12. Return a ranked candidate list.
13. Keep retrieval components independently testable.

### RRF calculation

For each FAQ candidate:

RRF score = sum of 1 / (60 + rank)

A candidate appearing in both retrieval lists receives contributions from both rankings.

### Important restrictions

- Do not replace BM25 with simple keyword matching.
- Do not interpret RRF score as probability.
- Do not introduce a separate reranking model.
- Do not use a second LLM for retrieval ranking.

### Testing

- Exact keyword match.
- Partial keyword match.
- Semantic-only match.
- Keyword-only match.
- Candidate present in both result lists.
- Duplicate FAQID handling.
- Ranking calculation.
- Empty retrieval results.

### Acceptance criteria

- Both retrieval methods operate independently.
- RRF combines their results correctly.
- Duplicate FAQIDs are removed.
- Original FAQ records remain associated with rankings.
- Retrieval output can be inspected and tested.

Status: NOT STARTED

---

## PHASE 5 — GEMINI FLASH-LITE QUERY UNDERSTANDING

### Objective

Implement multilingual query understanding and English query normalization.

### Pre-implementation checks

Before coding:

1. Verify the official Google Gemini API documentation.
2. Verify the supported Flash-Lite model identifier.
3. Verify the current Python SDK.
4. Verify the actual SDK request and response methods.
5. Record the selected SDK and model identifier.
6. Configure the model through environment variables.
7. Never guess model identifiers or SDK methods.

### Tasks

1. Configure Gemini API access on the backend.
2. Implement a reusable Gemini client.
3. Keep the API key in backend environment variables.
4. Create one query-understanding service.
5. Send the original user question.
6. Send relevant recent conversation context.
7. Detect the language and writing style.
8. Correct obvious spelling errors.
9. Correct grammar where appropriate.
10. Normalize the query into English.
11. Resolve basic contextual follow-up references.
12. Extract relevant entities.
13. Preserve product names.
14. Preserve model numbers and identifiers.
15. Preserve numerical values, units and prices.
16. Preserve the original question.
17. Validate the structured JSON response.
18. Handle invalid model output safely.
19. Handle API timeouts and provider errors.

### Required response fields

- original_query
- detected_language
- normalized_query
- entities

The normalized query must be a standalone, understandable retrieval question.

Example:

Previous context:
"We offer Product A, Product B and Product C."

New message:
"What is the price of the second one?"

Expected normalized query:
"What is the price of Product B?"

Expected original query:
"What is the price of the second one?"

Do not overwrite the original query.

### Few-shot examples

Prepare examples covering:
- English.
- Telugu script.
- Tenglish.
- Hindi script.
- Hinglish.
- Code-mixed questions.
- Misspellings.
- Informal language.
- Product names and model identifiers.
- Contextual follow-up questions.

### Testing

Test actual Gemini responses with representative questions.

Check:
- Language detection.
- Normalization quality.
- Entity preservation.
- Numerical preservation.
- Product-name preservation.
- Follow-up resolution.
- Structured output validity.
- Provider error handling.

### Acceptance criteria

- The configured model is verified and callable.
- The service returns validated structured results.
- The original query is preserved.
- Five language styles have representative tests.
- Contextual query normalization works in tested examples.
- API credentials remain private.

Status: NOT STARTED

---

## PHASE 6 — GEMINI FLASH GROUNDED ANSWER GENERATION

### Objective

Generate multilingual answers using retrieved FAQ evidence.

### Pre-implementation checks

1. Verify official Google documentation.
2. Verify the supported Gemini Flash model identifier.
3. Verify the current SDK and request format.
4. Configure the answer model separately from the normalizer model.
5. Do not add another provider or fallback model.

### Tasks

1. Implement a dedicated answer-generation service.
2. Accept the original user question.
3. Accept the detected language.
4. Accept relevant conversation context.
5. Accept retrieved FAQ records.
6. Pass FAQID, FAQ Query and FAQ Answer.
7. Create a strict grounding instruction.
8. Require the model to answer using the supplied FAQ evidence.
9. Preserve product names and numerical information.
10. Respond in the user's language.
11. Avoid unsupported details.
12. Handle partial answers.
13. Handle insufficient FAQ evidence.
14. Implement the predefined safe fallback.
15. Validate the answer-generation response.
16. Handle API errors and timeouts.

### Required behaviour

If sufficient relevant FAQ evidence exists:
- Generate a concise answer based on that evidence.

If evidence is insufficient:
- Return the configured safe fallback.

If the FAQ contains only part of the requested information:
- Answer the supported portion only when useful.
- Clearly state that the remaining information is not available.
- Do not invent the missing portion.

If the retrieved FAQs conflict:
- Do not invent a resolution.
- Return a safe response indicating that the information needs confirmation.

### Testing

- Direct FAQ answer.
- Paraphrased question.
- Multilingual answer.
- Unsupported price question.
- Unsupported warranty question.
- Unsupported product specification.
- Partial evidence.
- Contradictory FAQ evidence.
- Invalid provider response.
- Provider timeout.

### Acceptance criteria

- Final answers are generated using the configured model.
- Unsupported information is not fabricated in tested cases.
- Fallback behaviour works.
- Original language is respected.
- API failures are handled safely.

Status: NOT STARTED

---

## PHASE 7 — SESSION MEMORY AND SLIDING WINDOW

### Objective

Implement basic conversational continuity.

### Tasks

1. Create a session manager.
2. Generate unique session IDs.
3. Maintain a separate memory object for every session.
4. Store original user messages.
5. Store assistant responses.
6. Store relevant FAQIDs.
7. Store useful entity references.
8. Implement a configurable sliding window.
9. Set MAX_CONVERSATION_TURNS to 10 initially.
10. Retain only the most recent 10 complete turns in active context.
11. Include recent relevant context in query understanding.
12. Include recent relevant context in answer generation.
13. Ensure that follow-up references can be resolved.
14. Implement session reset.
15. Implement configurable session expiration.
16. Implement cleanup of expired sessions.
17. Prevent session mixing.
18. Document the limitations of process-local memory.

### Storage restrictions

Use Python in-memory storage.

Do not introduce:
- Redis.
- PostgreSQL.
- A separate vector database for conversation history.
- Cross-session memory.
- Long-term personalisation.

Use one backend worker for the MVP memory implementation.

Do not claim that sessions survive backend restarts.

### Testing

Test:
1. First user message.
2. Second message referring to the first answer.
3. "What is the second product?"
4. "What is its price?"
5. "Does it have a warranty?"
6. Language switching during the same conversation.
7. More than 10 conversation turns.
8. Sliding window eviction.
9. Session expiration.
10. Session reset.
11. Independent sessions.
12. Unresolvable references.

### Acceptance criteria

- Sessions are isolated.
- The sliding window works.
- Follow-up references work in representative tests.
- Old messages are not unnecessarily included.
- FAQ retrieval remains the factual authority.
- Reset clears the appropriate session context.

Status: NOT STARTED

---

## PHASE 8 — COMPLETE FASTAPI CHAT API

### Objective

Connect the AI pipeline, retrieval system and memory manager into a working backend.

### Tasks

Implement:

GET /health

POST /api/v1/chat

POST /api/v1/sessions/reset

Implement the controlled FAQ ingestion mechanism.

### Chat request flow

1. Validate incoming request.
2. Create or identify session.
3. Retrieve recent conversation history.
4. Call Gemini Flash-Lite.
5. Validate the normalized query.
6. Generate the MiniLM query embedding.
7. Run ChromaDB semantic retrieval.
8. Run BM25 retrieval.
9. Combine results using RRF.
10. Apply the tested relevance gate.
11. If sufficient evidence exists, call Gemini Flash.
12. Otherwise use the safe fallback.
13. Update session memory.
14. Return the validated response.

### API response

Return:
- session_id
- answer
- detected_language
- status
- faq_ids where applicable

### Additional requirements

- Pydantic request validation.
- Pydantic response validation.
- Maximum message length.
- Basic rate limiting.
- CORS configuration.
- Provider timeouts.
- Safe exception handling.
- Structured backend logs.
- No exposed secrets.

### Testing

Run the full backend test suite.

Test the API using real local requests.

Test both successful and failed provider interactions.

Use mocks only for isolated automated tests where external calls are not required.

### Acceptance criteria

- Health endpoint works.
- Chat endpoint works end to end.
- Session context is maintained.
- Retrieval is connected.
- Gemini integration is real.
- Fallback works.
- Reset works.
- API validation works.
- All critical backend tests pass.

Status: NOT STARTED

---

## PHASE 9 — REACT CHATBOT USER INTERFACE

### Objective

Build the complete user-facing Nio Lakshmi chatbot.

### Tasks

1. Create the widget launcher.
2. Create the chatbot window.
3. Create the chat header.
4. Add temporary robot artwork.
5. Create user message component.
6. Create assistant message component.
7. Create message list.
8. Create text input.
9. Create send button.
10. Implement Enter-to-send behaviour.
11. Implement loading indicator.
12. Implement error states.
13. Implement chat reset.
14. Connect to the FastAPI chat endpoint.
15. Handle session IDs.
16. Preserve the active session ID in sessionStorage if required.
17. Do not store the full conversation history in browser storage.
18. Implement responsive behaviour.
19. Implement open and close interactions.
20. Ensure that closing the chat does not remove the launcher.

### Design requirements

The interface should be:
- Friendly.
- Professional.
- Clean.
- Easy to understand.
- Mobile-friendly.
- Consistent across screen sizes.

Use temporary visual assets until official branding is supplied.

Do not spend excessive development time on animations or decorative effects.

### Testing

- Chat opens.
- Chat closes.
- Launcher remains visible.
- User message appears.
- Assistant response appears.
- Loading state works.
- Error state works.
- Session ID is maintained.
- Reset starts a new conversation.
- Mobile and desktop layouts work.

### Acceptance criteria

A user can complete a full chatbot conversation through the React interface using the actual backend.

Status: NOT STARTED

---

## PHASE 10 — EMBEDDABLE JAVASCRIPT WIDGET

### Objective

Make Nio Lakshmi independently embeddable into the existing company website.

### Tasks

1. Create a custom Web Component.
2. Mount the React application inside Shadow DOM.
3. Configure Vite production library/build mode.
4. Include the required frontend styles inside Shadow DOM.
5. Ensure that the host page does not need React.
6. Configure the backend API URL.
7. Generate widget.js.
8. Generate any required accompanying assets.
9. Document asset hosting requirements.
10. Test the widget on an independent HTML page.

### Required integration format

```html
<script src="https://chatbot.company.com/widget.js" defer></script>
```

The final script URL must be replaced with the actual deployed URL.

### Host page testing

Create a test HTML page containing:
- Header.
- Navigation.
- Buttons.
- Paragraphs.
- Existing CSS.
- Existing JavaScript interactions.

Load Nio Lakshmi into that page.

Verify:
- No global CSS modifications.
- No unwanted page layout changes.
- No interference with existing controls.
- No dependency on host React.
- Correct widget positioning.
- Correct launcher behaviour.
- Correct chat behaviour.
- Correct backend communication.

### Acceptance criteria

- Production widget bundle builds successfully.
- Widget loads through one script tag.
- Widget functions in an independent host page.
- Shadow DOM isolation is verified.
- Integration instructions are documented.

Status: NOT STARTED

---

## PHASE 11 — END-TO-END TESTING AND PROTOTYPE DEPLOYMENT

### Objective

Verify the complete MVP and prepare it for demonstration and integration.

### Testing tasks

#### A. FAQ knowledge tests

- Verify ingestion.
- Verify re-indexing.
- Verify original answers.
- Verify FAQID preservation.

#### B. Retrieval tests

- Exact question.
- Paraphrased question.
- Keyword-based question.
- Semantic question.
- Product-specific question.
- Unsupported question.

#### C. Multilingual tests

- English.
- Telugu.
- Tenglish.
- Hindi.
- Hinglish.
- Code mixing.
- Misspellings.

#### D. Memory tests

- Follow-up references.
- Product comparisons.
- First and second product references.
- Sliding window.
- Session reset.
- Session isolation.

#### E. Grounding tests

- Supported prices.
- Unsupported prices.
- Supported warranties.
- Unsupported warranties.
- Missing specifications.
- Incomplete FAQ evidence.
- Contradictory FAQ evidence.

#### F. Widget tests

- Launcher.
- Open and close.
- Desktop.
- Tablet.
- Mobile.
- Host website isolation.
- Backend unavailable.
- Network errors.

#### G. Security tests

- Missing API key.
- Invalid requests.
- Excessively long input.
- Unauthorised origin.
- Rate limiting.
- Prompt injection attempts.
- Secret exposure checks.

### Evaluation report

Prepare a test report containing:
- Test case.
- Expected behaviour.
- Actual behaviour.
- Pass/fail status.
- Identified issue.
- Corrective action.

Do not claim a success percentage without actual test results.

### Deployment preparation

1. Prepare backend Dockerfile.
2. Prepare frontend production bundle.
3. Prepare environment variable documentation.
4. Prepare AWS-compatible deployment instructions.
5. Prepare S3 and CloudFront widget hosting instructions where applicable.
6. Configure HTTPS-ready API access.
7. Configure production CORS.
8. Configure rate limiting.
9. Verify FAQ ingestion in the deployment environment.
10. Verify deployed health endpoint.
11. Verify deployed chat endpoint.
12. Verify widget loading from the deployed host.

Do not provision paid infrastructure without user approval.

### Final handover documentation

Prepare a README containing:
- Project overview.
- Architecture.
- Technology stack.
- Prerequisites.
- Local setup.
- Environment variables.
- FAQ file format.
- FAQ update and re-indexing.
- Backend execution.
- Frontend execution.
- Testing.
- Widget build.
- Website integration.
- Deployment.
- Known limitations.
- Troubleshooting.

### Acceptance criteria

The chatbot can be demonstrated end to end using the actual FAQ data and actual configured AI services.

The widget can be embedded in a separate test website.

Critical tests have passed.

Known limitations are documented.

The user has received the integration instructions.

Status: COMPLETED AS PROTOTYPE AND DEMO ON THE FREE TIER (owner decision 2026-12-09): Dockerfile verified, tests A-G run and reported in docs/TEST_REPORT.md, final README handover with local demo script written. NOT VERIFIED: answer-model groups (gemini-3.8-flash unavailable, paid switch off). OUT OF SCOPE: AWS deployment, production domains, proxy-header handling

---

# 4. CROSS-PHASE RULES

These requirements apply to every phase.

## 4.1 Dependency management

- Use compatible dependency versions.
- Pin or lock dependencies for reproducible installations.
- Avoid unnecessary dependencies.
- Document why every significant new dependency is required.
- Do not install packages from unverified sources.

## 4.2 Configuration

- Use environment variables.
- Provide .env.example.
- Do not commit .env.
- Do not expose API credentials.
- Do not hardcode production URLs.
- Do not hardcode secret values.

## 4.3 Code quality

- Use clear module separation.
- Use type annotations where appropriate.
- Use Pydantic for API data validation.
- Handle exceptions explicitly.
- Avoid duplicated logic.
- Keep functions focused.
- Add useful comments for non-obvious decisions.
- Do not overengineer.

## 4.4 Testing

- Run tests after implementation.
- Fix failures before proceeding.
- Do not delete failing tests merely to make the suite pass.
- Do not weaken assertions without explaining why.
- Do not claim external integrations work based only on mocks.

## 4.5 Documentation

After each phase update:
- README.md.
- CLAUDE.md if development rules or decisions need recording.
- IMPLEMENTATION_PLAN.md progress tracker.

Do not change PROJECT_SPEC.md without approval.

---

# 5. GLOBAL MVP ACCEPTANCE CHECKLIST

The following checklist determines whether Nio Lakshmi MVP 1.0 is complete.

## Knowledge and retrieval

- [ ] Excel ingestion works.
- [ ] Excel validation works.
- [ ] MiniLM embeddings work.
- [ ] ChromaDB persistence works.
- [ ] BM25 works.
- [ ] RRF works.
- [ ] Relevance validation works.
- [ ] FAQ re-indexing works.

## AI functionality

- [ ] Gemini Flash-Lite integration works.
- [ ] Gemini Flash integration works.
- [ ] English queries work.
- [ ] Telugu queries work.
- [ ] Tenglish queries work.
- [ ] Hindi queries work.
- [ ] Hinglish queries work.
- [ ] Grounded answers work.
- [ ] Safe fallback works.

## Conversation memory

- [ ] Session IDs work.
- [ ] Session isolation works.
- [ ] Sliding window works.
- [ ] Follow-up references work.
- [ ] FAQ references are retained.
- [ ] Session reset works.
- [ ] Session expiration works.

## User interface

- [ ] Launcher works.
- [ ] Chat window works.
- [ ] Close behaviour works.
- [ ] Desktop layout works.
- [ ] Mobile layout works.
- [ ] Error handling works.
- [ ] API integration works.

## Website embedding

- [ ] Web Component works.
- [ ] Shadow DOM works.
- [ ] Widget bundle builds.
- [ ] One-script integration works.
- [ ] Host page isolation is verified.

## Deployment and handover

- [ ] Docker configuration is verified.
- [ ] Environment configuration is documented.
- [ ] Backend deployment instructions exist.
- [ ] Widget hosting instructions exist.
- [ ] Integration instructions exist.
- [ ] Critical tests pass.
- [ ] Known limitations are documented.

---

# 6. PROJECT PROGRESS TRACKER

Update this section after every approved phase.

| Phase | Description | Status |
|---|---|---|
| 0 | Environment and project review | COMPLETED — VERIFIED (2026-12-08; evidence in docs/ENVIRONMENT.md; awaiting owner approval to start Phase 1) |
| 1 | Project foundation | COMPLETED — VERIFIED (2026-12-08; see README and Phase 1 report; awaiting owner approval to start Phase 2) |
| 2 | Excel ingestion | COMPLETED — VERIFIED (2026-12-08; 48 backend tests pass; real FAQ validated read-only: 80/80 valid; awaiting owner approval to start Phase 3) |
| 3 | MiniLM and ChromaDB | COMPLETED — VERIFIED (2026-12-08; 98 backend tests pass incl. real MiniLM; real FAQ checked read-only in scratch dirs; awaiting owner approval to start Phase 4) |
| 4 | BM25 and RRF | COMPLETED — VERIFIED (2026-12-08; 153 backend tests pass; mutation-checked; real indexes built and queried; awaiting owner approval to start Phase 5) |
| 5 | Gemini Flash-Lite | IMPLEMENTED — TESTS PENDING (committed 067b603, 2026-12-08; 56 live cases on invented text: dev 34/36, held-out 19/20; pending: native-speaker-reviewed real-topic evaluation, needs paid tier) |
| 6 | Gemini Flash answer generation | IMPLEMENTED — TESTS PENDING (committed 6ff7608; live evaluation of gemini-3.8-flash blocked by the free-tier quota and by owner decision until a paid tier) |
| 7 | Session memory and sliding window | COMPLETED — VERIFIED (committed c630eb1, 2026-12-08; ordinal rule tightened in 94c1ead) |
| 8 | FastAPI integration | IMPLEMENTED — TESTS PENDING (committed 7d1714d; greetings and thanks added 2026-12-09; pending: full answer with the approved gemini-3.8-flash, real-FAQ answers behind the privacy switch, gate re-calibration) |
| 9 | React chatbot UI | COMPLETED — VERIFIED (2026-12-09; 67 frontend tests mutation-checked, real-browser checks on four screen sizes, friendly timeout/daily-limit/rate-limit states, New conversation, real round trip to the real backend; caveats: Telugu/Hindi font rendering on real devices, native review of UI texts, full real-FAQ answer path blocked; awaiting owner approval) |
| 10 | Embeddable JavaScript widget | COMPLETED - VERIFIED in Chromium on clean and aggressive host pages; real FAQ answers not exercised (answer model still unavailable); S3/CloudFront documented, not deployed; non-localhost CORS needs owner approval |
| 11 | Testing and deployment | COMPLETED AS PROTOTYPE/DEMO (free tier); answer-model tests NOT VERIFIED; AWS deployment out of scope |

For every completed phase, record:
- Completion date.
- Files created or modified.
- Tests executed.
- Test results.
- Known limitations.
- Remaining issues.
- Next approved phase.

Do not change a status to COMPLETED — VERIFIED without actual verification.

---

# 7. FINAL INSTRUCTION TO CLAUDE CODE

You must follow this implementation plan in order.

Do not start by generating the entire application.

Start with Phase 0.

At each phase boundary, stop and wait for the project owner's approval.

When a requirement is technically ambiguous, ask for clarification rather than inventing an implementation.

When an external dependency or service is unavailable, report the blocker rather than creating a temporary substitute.

The final deliverable must be a working, tested Nio Lakshmi MVP 1.0 that follows PROJECT_SPEC.md.

END OF IMPLEMENTATION PLAN.
