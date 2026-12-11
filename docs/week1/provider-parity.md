# Provider parity: Amazon Bedrock vs Google (on paper)

Bedrock runs through our client on the trainer's key. Google (Gemini on Vertex AI / Model Garden)
is compared on paper only. "Parity" here means the same acceptance fixtures would pass and every
difference has a reason, not that both write the same words.

| Area | Amazon Bedrock (what we use) | Google Vertex AI (paper) | What changes in our client |
| --- | --- | --- | --- |
| Access boundary | Bearer API key in `AWS_BEARER_TOKEN_BEDROCK`, or IAM role in AWS | Service account / ADC OAuth token, project + region | New adapter reads its own credential from env; config gets project id |
| Request contract | Converse: `system`, `messages[].content[].text`, `inferenceConfig` | `generateContent`: `systemInstruction`, `contents[].parts[].text`, `generationConfig` | Only the adapter's body mapping |
| Structured output | Prompt + our schema check (Nova Lite) | `responseMimeType: application/json` + `responseSchema` | Can turn on native JSON mode; our `check_output` still runs |
| Response contract | `output.message.content`, `usage.inputTokens/outputTokens`, `stopReason` | `candidates[0].content.parts`, `usageMetadata`, `finishReason` (`SAFETY`, `MAX_TOKENS`) | Adapter maps finish reasons to our stop_reason so refusal checks work the same |
| Streaming | ConverseStream (event stream) | `streamGenerateContent` (SSE) | Not used; summary is shown whole after the gate |
| Quota / errors | 429 ThrottlingException, 5xx, ModelNotReady | 429 RESOURCE_EXHAUSTED, 503 UNAVAILABLE | Same transient set, same backoff; no client change |
| Safety layer | Bedrock Guardrails (ApplyGuardrail) | Model Armor / safety settings | Optional extra layer; doesn't replace our gate |
| Observability | CloudWatch invocation metrics, request id | Cloud Monitoring, response id | Our `llm_call` log line is the same on both |
| Data location | Region we pick (`us-east-1`); US geo inference profile | Region we pick (`us-central1` etc.) | Must stay US for the client; set in config |

Acceptance fixtures that must pass on any provider: the three eval claims (260014, 250902,
260015) through `check_output`, Dana's exact 250902 sentences, no decision wording, and the
unhappy-path tests in `tests/test_llm_client.py`.

Cost to swap: one adapter class (~60 lines), config fields, and one live eval run. Nothing in
`claim_summary.py`, the routes or the templates changes.
