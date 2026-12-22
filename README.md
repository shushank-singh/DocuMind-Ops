# DocuMind Ops

An end-to-end **Enterprise AI Knowledge, Agent & LLMOps Platform** built with **FastAPI**, **Flask**, **SQLite/SQLAlchemy**, **Hugging Face Transformers**, **NumPy**, **PEFT/LoRA**, **Java**, and **Docker**.

## Architecture & Features

- **Responsive web layout**
  - At widths up to 960 pixels, open chats and settings from the top-left menu. Tap outside the sidebar or press Escape to close it. Sampling parameters appear over the chat on small screens.
  - In landscape or above an on-screen keyboard, scroll within the area above the prompt to reach additional file and image controls. The composer adapts to the visible viewport without disabling pinch zoom.

- **Settings & usage**
  - Open **Settings & usage** at the bottom of the sidebar. Choose a reading size, spacing, accent, motion preference, send shortcut and Chat defaults. Save to keep them in this browser. **Reset defaults** followed by **Save changes** restores the defaults without deleting memory. **Memory** opens the existing session profile.
  - **Usage** shows 7 or 30 UTC days of saved replies, reported input and output tokens, average response time and activity by mode. Select a bar to see the daily count. Older logs without session ownership, direct API calls and regenerations are excluded. Deleting a conversation does not remove historical usage.
  - The request meter shows the current server process's rolling limit for your IP. Refresh for a new reading. Other devices behind the same IP can contribute. This meter cannot show Groq, Pollinations or Tavily balances.

- **Web composer**
  - Press Ctrl+/ (Cmd+/ on Mac) to focus the input. Enter sends, Shift+Enter adds a line, and Escape stops a streaming reply. The app chooses a tool for each message. Use **Tools** to override it for one request. Confirm before sending a search to Tavily.
  - Ask for a PDF, Word document, PowerPoint presentation, Excel workbook, CSV or Python file to download the result. For example, try “Save these notes as a PDF.” Files belong to the current chat and browser session.
  - Use **+** to attach documents, or drop them on the composer. Supported browsers on HTTPS or localhost also offer dictation. Your browser may use an external speech service. Review the draft before sending.

- **Adaptive generation**
  - Open **Advanced settings** from the chat menu. Blank fields adapt to the task. Enter numbers to override individual choices or clear them to restore automatic settings. The panel shows the latest request settings for regular chat, document questions and web search until refresh.
  - Explicit length requests take precedence over the saved answer length. A manual token limit caps generation independently. Limits are ceilings, so a brief answer can still use fewer tokens. To compare with the previous defaults, enter 0.7 for creativity, 0.9 for word variety and 1024 for the token limit.
- **Memory and personalization**
  - Open **Personalization** in the sidebar, enable personalization, choose a learning level, programming language and answer length, then save. The brain icon on a user message opens a draft note for review. Only explicit saves update your profile.
  - **Recall related messages from other chats** is optional and off by default. When both switches are on, Chat matches topic words against up to 150 recent user messages from other chats in this browser session, including older chats from before opt-in. Up to three excerpts of 320 characters each may go to the model. Document questions marked as RAG are excluded. Keep secrets out of chats. Delete a source chat to exclude it from future recall.
  - Start a new Chat in the same browser to try it. For example, save "I am learning Python and prefer short examples" and ask "Explain loops in my preferred language."
  - Regular Chat and same-session `/api/ask` send enabled profile fields to the configured model. Personalized answers bypass the response cache. Web search, document queries, image generation and agent tools receive no extra profile fields.
  - Uncheck personalization and save to pause it. **Clear memory** removes the profile from the database. Existing transcripts remain and may still contain details from earlier replies.
  - Access depends on the existing 30-day browser cookie. Clearing cookies or switching devices loses access without deleting the database row. Use persistent database storage to survive redeploys. Anyone sharing the browser session can view the profile.

- **Live web search (`app/web_search.py`)**
  - Set `TAVILY_API_KEY` in the server environment and restart. On Render, add it under Environment and redeploy. Keep your existing model settings.
  - In Chat, change Auto to **Web search**. For the API, POST `{"question":"What changed in the latest Python release?", "response_mode":"web"}` to `/api/ask`.
  - Each search sends the current question to Tavily. Include the topic in follow-ups and avoid private information. Attachments use document search. Regenerating runs another search and uses additional quota.
  - The configured model receives up to five results. Web answers arrive in one message with links to the retrieved pages. Check the pages for support before relying on a claim.

- **Core Web & Database (`app/main.py`, `app/database.py`, `templates/index.html`)**
  - FastAPI async web app with Jinja2 templates and SQLite persistence (`Conversation`, `Message`, `RequestLog`).
- **Local LLM Inference (`app/llm_service.py`)**
  - Runs `HuggingFaceTB/SmolLM2-135M-Instruct` locally with `AutoTokenizer` chat templates, token counting, and live sampling controls (`temperature`, `top_p`, `max_new_tokens`).
- **Document questions (`app/rag_service.py`, `app/document_answers.py`)**
  - Choose **RAG** and drop files on the composer. Remove individual queued files with ×. **Upload** indexes the batch without asking a question. Sending a question also uploads pending files first. If indexing fails, remove the problem file and retry.
  - Select the ready file count to review indexed passages per file or remove a document from this chat. Removal deletes its searchable text and vectors. Earlier messages and quotations remain in chat history.
  - Use **Summarize**, **Key points** or **Compare** to draft a question. Select a numbered citation to expand the supporting quote. Scanned PDFs require OCR before upload.
  - Select one or more PDF, TXT or Markdown files with **+**, ask a question and use **RAG** for follow-ups. Expand **Documents in this chat** to check the filenames.
  - Search combines BM25 keyword matching and cosine similarity. The local setup uses MiniLM. The cloud setup uses FastEmbed with BGE Small. The first upload may download model weights. If embeddings are unavailable, keyword search still works. Set `RAG_EMBEDDINGS=0` to disable embeddings.
  - Document questions shortlist up to 20 passages and normally keep six. The local setup uses `cross-encoder/ms-marco-MiniLM-L-6-v2` to score question and passage pairs. The first multi-passage query may download weights. FastEmbed-only installations, disabled embeddings and model failures use term coverage and adjacent words instead. Set `RAG_RERANK=0` and restart to compare with the original ranking. Run `python evaluate_rag.py` to compare both rankings on a small temporary corpus.
  - New uploads prefer paragraph and Markdown heading boundaries. Existing documents can be reranked immediately. Whole-document summaries still sample across sections.
  - Answers include source quotes with PDF page numbers or text passage numbers. The app checks quotes against retrieved text. Review the quotes to confirm the model's interpretation.
  - Each file can contain up to 10 MB and 500 passages. Scanned PDFs require OCR before upload. Retrieval sends up to six passages per question, so ask narrower questions for large collections.
  - The app stores filenames, extracted text and optional vectors in the chat database. Deleting a chat removes its documents. Use persistent storage for the database to retain files across redeployments. In cloud mode, retrieved passages and chat context go to the configured model provider.
- **Answer checks and evaluation**
  - Document Q&A, summaries, web answers and agent replies with document sources check citations per sentence. Numbers and English weekdays must appear in the evidence or calculator results. For paraphrases, the configured model reviews the claims and evidence in one additional call. That can increase latency and token costs. Failed checks hide the draft and may show excerpts or links. This checks consistency with sources, not whether the sources themselves are true. Ordinary chat does not receive external fact checking.
  - Run `py -m pytest -q` for regression tests and `py evaluate_answers.py --json` for 20 offline arithmetic checks. Use `python` instead of `py` on Linux.
  - Optional paid run: `py evaluate_answers.py --cloud --json`. This sends synthetic prompts to the configured provider. Add `--category comparison` to run just one category. A nonzero exit means a check failed. The 200 cases cover short general answers, Python output prediction, arithmetic, document questions, summaries, comparisons, conversation context, multilingual prompts and missing facts. They use temporary data and keyword retrieval. Exact matches and citation checks are regression signals, not a comprehensive accuracy score. Use `evaluate_rag.py` separately for neural retrieval.
- **Image generation (`app/image_service.py`)**
  - In **Image** mode, use **Inspire me** for a draft or write your own prompt (up to 1,200 characters). Scroll horizontally for more styles on small screens.
  - Open **Image gallery** from the sidebar or composer to search prompts and chat titles, filter by style, and preview a full image. Use the arrow keys to browse and Escape to close. **Reuse prompt** loads the subject, style and ratio into the current chat. Edit and send to create another image while keeping the original.
  - Choose **Image**, select a style and aspect ratio, and describe the scene. **Enhanced prompt** shows what was sent. **Download JPG** saves the current version. **Regenerate** replaces it on success, so download any version you want to keep first.
  - Prompts go to an external image provider. If `HF_TOKEN` is set, the app tries Hugging Face first. It uses Pollinations otherwise or if Hugging Face fails. Set `POLLINATIONS_API_KEY` on the server for authenticated requests. Public access can be limited. Keep keys out of source control.
  - Images are stored with the chat in the database. Deleting the chat deletes its images. The app fits output to the chosen dimensions, which can crop edges.
- **AI Agent & Tool Use (`app/agent_service.py`)**
  - Choose **Agent** and try “Count my messages, then multiply that count by 17.” Counts cover this browser session before the current turn. Attach a file and try “Find the monthly fee in my file, then calculate the annual cost.”
  - The cloud model uses native function calls. Local models can request a tool with JSON. Each turn allows up to four calls across `list_documents`, `search_docs`, `query_chat_stats` and `calculate`. A task can use up to five model requests. File access is limited to the current chat.
  - Multi-step answers show the tools used and retrieved excerpts. Check the excerpts against the answer. Standalone document questions retain the existing citation checks.
  - To submit a ticket, send `/ticket Login fails after password reset` in Agent mode. This sends the summary directly to the optional Java service. The model cannot submit tickets and regenerating a reply never resends one.
- **LLMOps & Monitoring (`app/ops_service.py`, `ops_dashboard.py`, `Dockerfile`)**
  - In-memory TTL response caching, sliding-window rate limiting, latency/token logging, a **Flask** monitoring dashboard, and Docker support.
- **Fine-Tuning, Evaluation & Java Microservice (`finetune_lora.py`, `evaluate_rag.py`, `java-ticket-service/TicketServer.java`)**
  - LoRA SFT fine-tuning with `peft`, RAG retrieval/faithfulness evaluation, and a Java HTTP ticketing service.

## Quick Start

1. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

2. **Start the Java Ticket Microservice (optional, for the Agent `/ticket` command):**
   ```powershell
   java java-ticket-service/TicketServer.java
   ```

3. **Start the FastAPI Chat + RAG + Agent app:**
   ```powershell
   uvicorn app.main:app --reload
   ```
   Open `http://127.0.0.1:8000`.

4. **Start the Flask LLMOps Dashboard:**
   ```powershell
   python ops_dashboard.py
   ```
   Open `http://127.0.0.1:5000`.

5. **Run RAG Evaluation or LoRA Fine-Tuning:**
   ```powershell
   python evaluate_rag.py
   python evaluate_rag.py --answers
   python finetune_lora.py
   ```
