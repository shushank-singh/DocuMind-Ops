# DocuMind Ops

An end-to-end **Enterprise AI Knowledge, Agent & LLMOps Platform** built with **FastAPI**, **Flask**, **SQLite/SQLAlchemy**, **Hugging Face Transformers**, **NumPy**, **PEFT/LoRA**, **Java**, and **Docker**.

## Architecture & Features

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
  - Select one or more PDF, TXT or Markdown files with **+**, ask a question and use **RAG** for follow-ups. Expand **Documents in this chat** to check the filenames.
  - Search combines BM25 keyword matching and cosine similarity. The local setup uses MiniLM. The cloud setup uses FastEmbed with BGE Small. The first upload may download model weights. If embeddings are unavailable, keyword search still works. Set `RAG_EMBEDDINGS=0` to disable embeddings.
  - Answers include source quotes with PDF page numbers or text passage numbers. The app checks quotes against retrieved text. Review the quotes to confirm the model's interpretation.
  - Each file can contain up to 10 MB and 500 passages. Scanned PDFs require OCR before upload. Retrieval sends up to six passages per question, so ask narrower questions for large collections.
  - The app stores filenames, extracted text and optional vectors in the chat database. Deleting a chat removes its documents. Use persistent storage for the database to retain files across redeployments. In cloud mode, retrieved passages and chat context go to the configured model provider.
- **Image generation (`app/image_service.py`)**
  - Choose **Image**, select a style and aspect ratio, and describe the scene. **Enhanced prompt** shows what was sent. **Download JPG** saves the current version. **Regenerate** replaces it on success, so download any version you want to keep first.
  - Prompts go to an external image provider. If `HF_TOKEN` is set, the app tries Hugging Face first. It uses Pollinations otherwise or if Hugging Face fails. Set `POLLINATIONS_API_KEY` on the server for authenticated requests. Public access can be limited. Keep keys out of source control.
  - Images are stored with the chat in the database. Deleting the chat deletes its images. The app fits output to the chosen dimensions, which can crop edges.
- **AI Agent & Tool Use (`app/agent_service.py`)**
  - ReAct-style agent loop with `search_docs`, `query_chat_stats`, `calculate`, and `create_ticket` tools.
- **LLMOps & Monitoring (`app/ops_service.py`, `ops_dashboard.py`, `Dockerfile`)**
  - In-memory TTL response caching, sliding-window rate limiting, latency/token logging, a **Flask** monitoring dashboard, and Docker support.
- **Fine-Tuning, Evaluation & Java Microservice (`finetune_lora.py`, `evaluate_rag.py`, `java-ticket-service/TicketServer.java`)**
  - LoRA SFT fine-tuning with `peft`, RAG retrieval/faithfulness evaluation, and a Java HTTP ticketing service.

## Quick Start

1. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

2. **Start the Java Ticket Microservice (optional, for agent `create_ticket` tool):**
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
