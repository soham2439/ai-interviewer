# Cadence · AI Interviewer

Practice a technical, behavioral or situational interview in your browser. Choose a role, import skills from a résumé, and answer by typing or speaking. After each answer, compare your explanation with a four-point guide. The next question adapts to the concepts you covered.

![Cadence practice studio showing the interview builder](docs/practice.png)

[See the four areas to cover on a Redis question](docs/question.png) · [View an example answer review on mobile](docs/feedback.png)

## Run on your computer

Use Python 3.12. On Windows, double-click [run.bat](run.bat) to create the virtual environment, install the app and start the server. For a manual install, run these commands from the repository root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn interviewer.api:app --host 127.0.0.1 --port 8100
```

On Linux or macOS, substitute `.venv/bin/python` for `.\.venv\Scripts\python.exe`. Visit [the practice studio](http://127.0.0.1:8100) or inspect the [interactive API](http://127.0.0.1:8100/docs). Use a recent Chrome or Edge browser for microphone and camera access.

Alternatively, run `docker compose up --build`. The container binds to loopback and saves interviews and downloaded Whisper weights in the `practice-data` volume. Use `docker compose down` to stop it. The default image runs the CPU profile.

## Find jobs

Choose a focus area and import a résumé in **Practice**, then open **Jobs**. You can also use **Find jobs using my interview skills** in a completed report. Edit skills, filter by location or choose **Internships only**. Each result links to the employer and shows which skills or role matched. Searching does not submit an application.

The first search starts a background worker that reads the [Greenhouse public Job Board API](https://developers.greenhouse.io/job-board.html#list-jobs). Only employer board tokens go to Greenhouse. Matching stays on the app server. The jobs database stores public listing metadata, role tags and skill tags. It does not store the candidate profile. Interview history keeps its existing retention settings.

- The worker refreshes each board hourly while the server runs. Reopen Jobs or press **Find matches** to see the latest results. A cold start may take a few seconds.
- A complete board response replaces only changed rows in one SQLite transaction. A missing posting is withdrawn immediately after a successful sync. Invalid snapshots and outages preserve the previous data for at most 48 hours. The interface flags failed updates.
- SQLite FTS5 retrieves up to 600 candidates with BM25 over normalized role and skill tags. The app prioritizes matching roles, then shared skills, with BM25 as the tie breaker. It displays up to 12 distinct links. This is lexical matching using the practice skill vocabulary. A listing can match on role alone. Check seniority, eligibility and availability on the employer page.
- Location matches a substring of the employer's location field. Bangalore and Bengaluru are interchangeable, as are Gurgaon and Gurugram. Internship filtering checks job titles. Neither search covers every employer.
- The local server needs SQLite with FTS5. No additional package or API key is required. The Docker image stores its job cache in the existing data volume.

| Environment variable | Default | Purpose |
| --- | --- | --- |
| CADENCE_JOB_BOARDS | stripe,groww | Comma-separated Greenhouse tokens. Set to an empty string to disable outbound job requests. |
| CADENCE_JOB_INTERVAL | 3600 | Seconds between refresh cycles, minimum 300. |
| CADENCE_JOB_DB | jobs.sqlite3 | Separate writable file for public listings. Use a different file from the interview database. |

To test the API, send a JSON POST to `/api/jobs` with `{"role":"Backend","skills":"Python, SQL","location":"Bengaluru","internships":false}`. A 202 response means the first sync is running. Retry after a short delay. A 200 response includes jobs, source health and the total indexed count before filtering.

## Try a session

1. Choose **Backend**, **Technical**, **Medium**, and **3 questions**. Add `Redis` as a skill or import a plain-text or selectable-text PDF résumé up to 2 MB and ten pages.
2. Type your explanation or press **Record answer**. Stop the recording, review the transcript and make corrections. Each recording lasts up to two minutes. The countdown is a practice aid and typing stays available after it ends.
3. Optionally enable the camera for framing and lighting tips. Disable it at any time. Audio and video are excluded from the score.
4. Press **Check answer** to compare your explanation with the guide. Follow the reading link for technical background.
5. Finish the set to download a PDF, or use **History** to resume later. A session saves after each submission. Unsubmitted drafts are discarded on navigation.

## How the agents work

[LangGraph](interviewer/workflow.py) runs a bounded state transition per request. SQLAlchemy persists each completed transition. An answer must include the current revision, so a second tab cannot advance the same question twice.

```mermaid
flowchart LR
    A[Resume] --> B[Question]
    B --> C[Wait for answer]
    C --> D[Interview]
    D --> E[Evaluation]
    E --> F[Feedback]
    F -->|More questions| B
    F -->|Complete| G[Report]
```

| Agent | Behavior |
| --- | --- |
| Resume | Matches whole skills such as Python, C++, C#, RF-DETR and SQL. Removes raw résumé text before persisting the session. |
| Question | Queries a FAISS inner-product index using the role, matched skills and the previous missed concept. Filters seen topics, prefers the requested level and reranks by role and skills. The selected passage grounds either a catalog prompt or the optional QLoRA generator. |
| Interview | Checks the current question and processes one answer against the saved conversation. |
| Evaluation | Compares the answer to the four concepts in the selected guide passage. Uses keyword overlap with synonyms and optional MiniLM similarity. |
| Feedback | Shows matched and missed concepts. A score of at least 75% raises the target level. At most 25% lowers it. If that level is exhausted, retrieval picks the nearest available one. |
| Report | Aggregates coverage and review priorities. [ReportLab](interviewer/report.py) lays out the saved answers and feedback on demand. |

The [catalog](interviewer/catalog.py) combines 44 questions from the original Tkinter project with 65 new prompts, including SQL indexing, CNNs, detection metrics, API design, C++ ownership, GitHub Actions and network protocols. [Reading links](interviewer/reading.py) accompany all 38 technical topics. The guide contains original summaries. External pages are opened only if you follow a link.

Each technical question shows [four points to cover](interviewer/cues.py) before you answer. The same points apply to all difficulty levels and any generated question for the topic. For example, a Docker question about images and containers can also ask you to discuss build dependencies and repeatable deployments. The detailed reference appears after submission.

Coverage is a practice heuristic. Matching words or similar phrases can score well even when a statement is incorrect. Concise or unconventional answers can miss matches. Verify the reasoning independently. Avoid using these scores for hiring decisions.

## What changed after fine-tuning

The comparison uses Qwen2.5-0.5B-Instruct with the [bundled adapter](training/adapter/) enabled and disabled. Both runs used greedy decoding and 4-bit NF4 weights on a GTX 1650. Ten held-out prompts cover four technical topics. These checks measure question generation. Candidate assessment requires a separate evaluation.

| Check | Base | QLoRA |
| --- | ---: | ---: |
| One question ending in a question mark | 8/10 | 10/10 |
| Passed the model client's format and relevance checks | 4/10 | 9/10 |
| Passed the final topic, difficulty and terminology checks | 1/10 | 6/10 |
| Distinct questions | 7/10 | 8/10 |

The model repeated a Docker question at two difficulty levels and suggested a misleading TCP comparison involving a UDP acknowledgment. The display filter now rejects ungrounded protocol names and generic hard questions. This guard was revised after inspecting the examples, so its result is a regression measurement. Rejected generations use the original guide.

Inspect [all base predictions](docs/evaluation/baseline.json), [adapter predictions](docs/evaluation/evaluation.json) and the [training record](docs/evaluation/run.json). Run `python -m training.rescore` after evaluation to recheck stored predictions against any updated display logic.

## Models and devices

The base install requires no API key. Text sessions run offline after installation. Model downloads require connectivity on first use unless you point to cached files. Restart the app after changing environment variables.

| Capability | Setup |
| --- | --- |
| Speech | The browser captures mono PCM at 16 kHz. WebRTC VAD detects 30 ms speech frames, rejects silence and trims quiet edges. Faster-Whisper runs int8 on CPU. The default `tiny.en` recognizes English. Set `INTERVIEW_WHISPER` to a local faster-whisper model directory or a model name such as `small` for multilingual input. |
| Camera | OpenCV computes frame brightness and uses its frontal-face cascade. With the model extras installed, set `INTERVIEW_CAMERA=rfdetr` to run [RF-DETR Nano](https://rfdetr.roboflow.com/latest/learn/run/detection/) on CPU. Set `INTERVIEW_RF_WEIGHTS` to a trusted local Nano checkpoint or let RF-DETR download the standard model. This mode checks person boxes. |
| Semantic retrieval | The default uses character TF-IDF vectors in FAISS. Install the model extras and set `INTERVIEW_EMBEDDER=sentence-transformers/all-MiniLM-L6-v2` for normalized dense vectors and sentence-level rubric similarity. A local MiniLM directory also works. |
| Question generation | Follow the [QLoRA training, evaluation and serving guide](training/README.md). Run the local model server separately, then set `QUESTION_MODEL_URL=http://127.0.0.1:8002/v1` in the app environment. The server receives only a technical reference and previous questions. Invalid, repeated or unavailable generations fall back to the catalog. Each displayed question indicates its source. |

Install the optional model packages with `python -m pip install -r requirements-models.txt` in the app environment. Install the [appropriate PyTorch build](https://pytorch.org/get-started/locally/) first if you need a specific CPU or GPU build. The training environment is separate.

## Data and deployment

- The original desktop questions and concept rubrics live in [legacy.py](interviewer/legacy.py). The browser experience keeps the timer, practice history and PDF export. Framing feedback concerns lighting, positioning and distance. The system makes no inferences about personality, emotions or confidence.
- Résumé files, camera frames and raw audio are processed transiently. The database stores settings, matched skills, submitted answers, questions, assessment results and timestamps in plain text. Session ownership uses a random HttpOnly SameSite cookie with a 90-day lifetime. The database stores a digest of the cookie. LangSmith tracing is disabled during graph execution, including when tracing is enabled in the developer's shell.
- Use **History → Delete** to remove an interview. Clearing cookies loses access to history and does not delete server records. Keep this local, single-user app behind an authenticated proxy with HTTPS and upload limits if deploying beyond loopback. Configure `INTERVIEW_HOSTS` with a comma-separated list of permitted hostnames.
- SQLite uses `cadence.sqlite3` by default. For PostgreSQL, install `psycopg[binary]`, create an empty database and set `DATABASE_URL` to a SQLAlchemy `postgresql+psycopg://` URL using your secret manager. Tables are created at startup.
- Browser media requests go to the same application server. No third-party transcription API is required. Model downloads and optional API documentation assets can contact their public hosts. Optional generation accepts only a loopback endpoint in the same network namespace.

## Verify

Run from the app environment.

```powershell
python -m pip install -r requirements-dev.txt
python -m pip check
ruff check interviewer tests
python -m pytest -q
python -m playwright install chromium
$env:RUN_BROWSER = "1"
python -m pytest tests/test_browser.py -q
```

The browser suite runs Uvicorn with a temporary database and tests 375 px and 1366 px viewports. A canvas supplies a dark video stream for the OpenCV lighting check. The test disconnects the stream and checks that the user can restart the camera. It also checks PDF export, history and deletion. The tests never open physical devices.

Set `CHROME_CHANNEL=chrome` to use an installed Chrome. Set `TEST_SPEECH_WAV` to a local spoken WAV file to test the browser recording path and Whisper transcription. Set `CAPTURE_UI=1` for screenshots under `tmp/screens`. The [CI workflow](.github/workflows/checks.yml) also builds and health-checks the container.

### Optional device-independent checks

On Windows, generate a short spoken example with the built-in speech synthesizer. The first test sends the local file through WebRTC VAD and Whisper. The browser test feeds the same file through Chromium's simulated microphone. Use a Windows English voice for the example below.

```powershell
$env:TEST_SPEECH_WAV = .\tests\sample-speech.ps1
$env:TEST_SPEECH_WORDS = "database index search"
python -m pytest tests/test_local_models.py -k speech -q
$env:RUN_BROWSER = "1"
python -m pytest tests/test_browser.py -q
```

To check the actual RF-DETR Nano checkpoint, install the optional model packages and point `INTERVIEW_RF_WEIGHTS` to the local file. The test uses the portrait bundled with Matplotlib. It checks that the pretrained COCO model finds one person, including when the raw category IDs have gaps. This check needs no webcam.

```powershell
$env:INTERVIEW_RF_WEIGHTS = ".models/rf-detr-nano.pth"
$env:RUN_RFDETR = "1"
python -m pytest tests/test_local_models.py -k person -q
```

Each model consumes additional memory. On smaller machines, stop the app before running the checks and run each command separately. The base CI tests use lightweight fixtures. Actual model tests require their respective environment variables and checkpoints.

The [media implementation](interviewer/media.py), [FAISS retrieval and scoring](interviewer/retrieval.py) and [API contract](interviewer/api.py) can be tested independently. The bundled typefaces are distributed with their [DM Sans](interviewer/web/dm-sans-LICENSE.txt) and [Source Serif 4](interviewer/web/source-serif-4-LICENSE.txt) licenses.
