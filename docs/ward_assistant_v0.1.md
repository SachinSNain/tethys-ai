# Ward assistant v0.1

**Status: offline tests pass. The live AI service has not been tested, so LLM integration is not complete.** No API login was set up on the computer used. The fixed-rule mode works without one.

## How it works
1. **Scope check:** code blocks common questions about forecasts, flood probability, water depth, safety and May 2025. This is a word list, so it may miss some wording or block a harmless question.
2. **Ward check:** code matches ward names. It asks the user to choose if two wards share a name, or to select a ward that is not already selected.
3. **Retrieval:** code collects the checked ward facts and up to 3 approved project passages, using keyword search. It removes lines that mention May 2025. Model score files and private BBMP points are never searched.
4. **Optional AI:** if the user turns it on, one request goes to Claude (`claude-opus-5-5`). The model has no tools or file access. If Claude declines for safety reasons, the API may retry with another Claude model.
5. **Claim checks:** every claim needs a known source ID. Numbers written as digits must appear in its sources, and many number words are rejected. Ward values must name and cite the right ward, and claims cannot mix numbers from several wards. Some unsafe wording is blocked. **One failed claim rejects the whole AI answer.**
6. **Fallback:** if AI is off or fails, the app uses the fixed rules and, if they do not cover the question, shows related project text. Error details are not shown.

**The checks do not prove that a sentence is true.** For example, a sentence could use a correct number but explain it badly. The app shows the sources so people can check.

## Privacy and cost
AI is **off by default**. When it is on, the question, the selected or named wards' summary data (including public evidence IDs and dates) and the approved passages are sent to Anthropic. Do not enter personal information. API use may cost money. Each request allows up to 4,000 output tokens, waits up to 45 seconds per try and can retry once. Set a spending limit in the Anthropic Console.

## Set up and test
Install the requirements. To use AI, set `ANTHROPIC_API_KEY` on your computer or use another login supported by the Anthropic SDK. **Never put a key in the repo.**

```console
python -m scripts.test_ward_assistant
python -m scripts.test_ward_app
python -m streamlit run app/ward_dashboard.py
```

The tests use fake AI replies and make no API calls. They cover correct answers, made-up numbers and sources, mixed-up wards, unsafe wording, hidden instructions, duplicate ward names, refusals, cut-off replies and service errors.

On 2 December 2026, all eight assistant checks passed offline. In the local browser, “Compare susceptibility” returned the fixed-rule answer with its source labels. Live questions, source checking and fallback logging remain pending approval for API access, cost and data sharing.

**Before calling this complete,** a team member with API access should:
1. Run a fixed set of questions with AI turned on.
2. Compare every answer with its sources.
3. Record how often the app falls back, and any incorrect answers.
