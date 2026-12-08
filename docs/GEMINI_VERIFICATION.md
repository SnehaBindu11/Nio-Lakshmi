# Gemini API verification record (Phase 5 pre-implementation checks)

Verified: **2026-12-08**. Status: **model and API choice PENDING OWNER APPROVAL** (nothing below is configured yet; model identifiers in `.env.example` stay blank until approved).

## Sources read (official, fetched 2026-12-08)
`ai.google.dev` now redirects to `aistudio.google.com/docs`. Pages read: `/docs/models`, `/docs/deprecations`, `/docs/pricing`, `/docs/models/gemini-3.5-flash-lite`, `/docs/models/gemini-3.8-flash`, `/docs/whats-new-gemini-3.6` (Flash-Lite 3.5 migration), `/docs/whats-new-gemini-3.8`, `/docs/get-started.md`, `/docs/structured-output.md`, `/docs/thinking.md`, `/llms.txt`. Re-verify before any change: these pages change often.

## Candidate models (from the docs and from `models.list` with the project key)
| Model id | Status (docs) | Shutdown | Verdict |
|---|---|---|---|
| `gemini-3.5-flash-lite` | Stable, released 2026-07-21 | none announced | **Recommended Flash-Lite role** |
| `gemini-3.8-flash` | Stable, released 2026-09-02 | none announced | **Recommended Flash role** |
| `gemini-3.6-flash` | Stable, 2026-07-21 | none announced | Alternative Flash (same price) |
| `gemini-3.1-flash-lite` | Stable | earliest **2027-05-07**, replacement 3.5-flash-lite | Rejected (shutdown) |
| `gemini-2.5-flash-lite` | not deprecated | none | Rejected (access requires prior 2.5 usage; older) |
| `gemini-2.5-flash`, `gemini-3.5-flash`, `gemini-3.7-flash` | deprecated / withdrawn | n/a | **Rejected: the endpoint silently re-routes to a different model** (violates the no-silent-model-switch rule) |
| `gemini-4-hydrogen` / `-neon` / `-carbon` | released Nov 2026, no shutdown announced | none | Not "Flash"/"Flash-Lite" roles named in the spec; hydrogen/neon cost $1.50 / $7.50 per 1M tokens. Owner decision if ever wanted. |

## Pricing (paid tier, per 1M tokens, standard)
| Model | Input | Output (includes thinking tokens) |
|---|---|---|
| gemini-3.5-flash-lite | $0.30 | $2.50 |
| gemini-3.8-flash | $0.75 through 2026-12-31, **$1.50 from 2027-01-01** | $3.75 through 2026-12-31, **$7.50 from 2027-01-01** |
Free tier: free of charge, but the docs state **free-tier content is used to improve Google's products ("Used to improve our products: Yes"); paid tier: No.** Which tier the project key is on is unknown (to be confirmed by the owner) and matters because real FAQ-related text is sent to the API.
Rough cost estimate (assumptions, to be measured in Phases 5-6): about 2,000 input + 150 output tokens per Flash-Lite call and 2,500 input + 500 output per Flash call gives roughly $0.001 + $0.0075 per chat message at 2027 prices (about $8-9 per 1,000 messages).

## API behaviour that the implementation must respect (from the docs)
- `temperature`, `top_p`, `top_k` are deprecated for these models (ignored now, HTTP 400 in future generations) and `candidate_count` is unsupported: **never send them**. Determinism comes from explicit system instructions and structured output.
- Prefilled model turns (request ending with a `model` turn) return HTTP 400.
- `thinking_budget` is replaced by `thinking_level`. gemini-3.5-flash-lite: default `minimal` (also low/medium/high). gemini-3.8-flash: default `medium`, **`minimal` is not supported**. Thinking tokens are billed as output.
- The docs call `generateContent` a **legacy** API and say to use the **Interactions API** (`client.interactions`) by default. The Interactions endpoint is served under `/v1beta/`.
- `store=False` makes the call stateless: conversation memory stays in our backend (matches the session-memory design). The default is server-side stored interactions.

## SDK: google-genai 3.8.0 (owner-approved, pinned)
Direct dependencies: anyio, google-auth[requests], httpx2, pydantic, requests, tenacity, websockets, typing-extensions, distro, sniffio (adds cryptography, cffi, pyasn1 transitively). `httpx2` also removes Starlette's test-client `httpx2` warning. Verified from the installed package:
- `genai.Client(api_key=...)`; `client.interactions.create(*, model, input, system_instruction, generation_config, response_format, store, timeout, previous_interaction_id, tools, ...)`; async twin `client.aio.interactions`.
- Result: `interaction.output_text`, `.status`, `.model`, `.usage` (`total_input_tokens`, `total_output_tokens`, `total_thought_tokens`).
- Structured output: `response_format={"type": "text", "mime_type": "application/json", "schema": Model.model_json_schema()}`; thinking: `generation_config={"thinking_level": "minimal"}`.
- Errors: `google.genai.errors.APIError` (`code`, `status`, `message`) with subclasses `ClientError` and `ServerError`.
- Legacy path also available: `client.models.generate_content(model=, contents=, config=GenerateContentConfig(...))`.

## One live call (2026-12-08)
Model `gemini-3.5-flash-lite`, Interactions API, `store=False`, `thinking_level=minimal`, JSON schema response, with the neutral example question from the specification. Result: status `completed`; the model reported by the API equals the model requested (no re-routing); 48 input / 55 output / 0 thinking tokens; the output validated against the Pydantic schema; the original query was returned verbatim; language detected as "Hinglish"; the normalized query was "What products do you have available?". A single call is not evidence of reliability: quality is measured in Phase 5 testing. An earlier `models.list` call confirmed the key is valid and lists 28 models.
Not yet verified: `gemini-3.8-flash` generation (Phase 6, after approval).
