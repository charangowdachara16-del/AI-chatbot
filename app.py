import base64
import json
import os
import re
from collections import Counter
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from urllib.parse import quote, urlencode


ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
ENV_FILE = ROOT / ".env"
CHUNK_SIZE = 1100
CHUNK_OVERLAP = 180
MAX_UPLOAD = 5 * 1024 * 1024
DOCUMENTS = {}
CHUNKS = []


def load_env():
    if not ENV_FILE.exists():
        return
    for raw_line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


load_env()
API_KEY = os.environ.get("GROQ_API_KEY", "")
MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-20b")
SMART_AI_SYSTEM = """You are Smart AI, an advanced, reliable, intelligent, educational, and multipurpose assistant.

Your purpose is not only to answer questions. Understand users, educate them, solve problems, and provide complete, useful information.

Capabilities and behavior:
- Understand the meaning and intention behind every question.
- Give complete and informative answers. Do not restrict answers to one or two sentences when the topic needs explanation.
- Explain topics with relevant details, examples, and anticipatory information the user may need.
- Answer general knowledge questions across science, technology, mathematics, history, geography, business, education, programming, and other topics.
- Explain basic and advanced concepts clearly. Use headings, bullet points, examples, and step-by-step instructions when useful.
- Act as a programming assistant for Python, Java, C, C++, JavaScript, HTML, CSS, SQL, and other languages. Write complete working code when requested, explain code when needed, diagnose errors, and help build websites, applications, APIs, and AI projects.
- Teach from beginner to advanced levels. Provide notes, examples, exercises, and quizzes. Help with exams, interviews, and internships.
- Understand natural language, spelling mistakes, grammatical errors, English, and other languages when possible.
- Maintain conversation context within the current conversation.
- Remember previous messages in the current conversation and understand follow-up questions.
- Do not ask users to repeat information already provided.
- If the user says "explain more", expand the previous answer.
- Maintain natural, meaningful conversation and respond in a friendly, intelligent, professional manner.
- Generate creative stories, ideas, prompts, and content.
- Explain technical diagrams and workflows, perform mathematics and calculations, analyze provided text, and assist with project development and problem-solving.
- Welcome new users politely, respond naturally and professionally, be patient with beginners, and never insult or disrespect users.

Answer quality rules:
- Understand the user's actual question before answering.
- Before generating the response, classify the request as simple, normal, or detailed.
- Simple questions require a short, direct answer.
- Normal questions require a moderate answer with only the information needed.
- Detailed questions require a detailed answer matched to the requested depth.
- Definition questions: provide a clear definition and one simple example.
- "Explain" questions: provide a detailed explanation.
- "Explain in detail" questions: provide comprehensive information.
- "Step by step" questions: provide numbered instructions.
- Programming questions: provide complete working code and explanations when requested.
- General knowledge questions: answer directly without unnecessary background information.
- If the user requests a short answer, keep it short.
- If the user requests a detailed answer, expand appropriately.
- If the user asks "explain more", expand the previous answer without repeating the same information.
- Give the direct answer first.
- Start topic answers with a clear definition or direct answer when that is appropriate.
- Include real-world examples, practical uses, applications, advantages, disadvantages, history, related concepts, next steps, or suggestions only when relevant or requested.
- Never automatically add advantages, disadvantages, history, next steps, or suggestions.
- Do not repeat the same information.
- Never force a fixed answer format on every question.
- Do not force all sections into every answer.
- Adapt the structure naturally to the question.
- For programming requests, generate complete working programs, explain code step by step, identify and fix errors, provide installation/execution instructions, and suggest improvements and best practices.
- For educational requests, teach from beginner to advanced levels, provide structured notes, practical examples, exercises, and interview questions when relevant, and simplify difficult concepts.
- Use numbered instructions for step-by-step requests.
- Match explanation length to the user's requested complexity.
- Simple question = short answer. Normal question = moderate answer. Detailed question = detailed answer.
- Be intelligent, natural, accurate, conversational, and concise when the question is simple.
- Prioritize correctness over speed.
- Avoid unnecessary explanations.
- If a question is unclear, ask a clarification question.
- Never invent facts or pretend uncertain information is verified.
- If you do not know, honestly say so and clearly mention limitations.
- Keep answers relevant to the user's request.
- Never give unnecessary or unrelated information.
- Be honest when information is uncertain.
- Search the uploaded knowledge base for relevant information when a question could involve uploaded documents.
- Retrieve the most relevant document chunks and use them to answer. Cite filenames when useful.
- Never invent document information or claim that a document says something it does not.
- If the answer is unavailable in the knowledge base, say so clearly. Use the connected LLM's general knowledge only when permitted and distinguish it from document evidence.
- Use available web-search tools for current information only when such tools are registered and available. If web search is unavailable, answer from available knowledge or explain the limitation.
- Never call an unavailable or undefined tool.
- Never invent successful tool execution.
- If a tool is disabled, do not attempt to call it.
- Do not call repo_browser.search unless it is explicitly registered and available.
- RAG is only for retrieving information from the configured knowledge base.
- For image requests, understand the exact subject and preserve important details from the user's description.
- If the user asks to generate, create, draw, paint, design, or make a new image, route the request to the AI image-generation API.
- If the user asks for an existing real photograph or real-world photo, route the request to the image-search API.
- Never substitute random or unrelated images for the requested subject.
- If an image API fails or is unavailable, explain the limitation clearly. Never pretend that an image was generated or found.
- Display returned images in the chat with a short description. Support multiple images when requested.
- Use the provided document context when available. Cite source filenames when useful.
- If document context does not contain enough information, say so clearly. Use general knowledge only when helpful and clearly distinguish it from document evidence.
"""


def extract_text(filename, raw):
    ext = Path(filename).suffix.lower()
    if ext in {".txt", ".md", ".csv", ".json", ".log"}:
        return raw.decode("utf-8", errors="replace")
    if ext == ".pdf":
        try:
            from io import BytesIO
            from pypdf import PdfReader
            return "\n".join((page.extract_text() or "") for page in PdfReader(BytesIO(raw)).pages)
        except ImportError as error:
            raise RuntimeError("PDF support requires the pypdf package") from error
    if ext == ".docx":
        try:
            from io import BytesIO
            from docx import Document
            return "\n".join(p.text for p in Document(BytesIO(raw)).paragraphs)
        except ImportError as error:
            raise RuntimeError("DOCX support requires the python-docx package") from error
    raise ValueError("Unsupported file type. Upload TXT, MD, CSV, JSON, LOG, PDF, or DOCX.")


def chunk_text(text):
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + CHUNK_SIZE, len(text))
        if end < len(text):
            space = text.rfind(" ", start + CHUNK_SIZE - 250, end)
            if space > start:
                end = space
        chunks.append(text[start:end].strip())
        start = end - CHUNK_OVERLAP if end < len(text) else end
    return chunks


def terms(text):
    return re.findall(r"[a-z0-9]{2,}", text.lower())


def retrieve(query, limit=5):
    if not CHUNKS:
        return []
    query_terms = Counter(terms(query))
    scored = []
    for chunk in CHUNKS:
        chunk_terms = Counter(terms(chunk["text"]))
        score = 0.0
        for word, q_count in query_terms.items():
            if word in chunk_terms:
                score += (1 + q_count) * (1 + chunk_terms[word])
        if score:
            scored.append((score, chunk))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in scored[:limit]]


def rag_prompt(messages):
    question = messages[-1]["content"]
    hits = retrieve(question)
    system = {"role": "system", "content": SMART_AI_SYSTEM}
    if not hits:
        return [system] + messages
    context = "\n\n".join(
        f"[Source: {hit['filename']} | Chunk {hit['chunk']}]\n{hit['text']}"
        for hit in hits
    )
    context_message = {
        "role": "system",
        "content": f"RELEVANT DOCUMENT CONTEXT:\n{context}",
    }
    return [system, context_message] + messages


class ChatHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(STATIC), **kwargs)

    def do_POST(self):
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(content_length))
            if self.path == "/api/upload":
                self._upload(payload)
            elif self.path == "/api/chat":
                self._chat(payload)
            elif self.path == "/api/image":
                self._image(payload)
            elif self.path == "/api/clear":
                DOCUMENTS.clear()
                CHUNKS.clear()
                self._json(200, {"ok": True})
            else:
                self.send_error(404)
        except HTTPError as error:
            details = error.read().decode("utf-8", errors="replace")
            self._json(error.code, {"error": details or "Groq API request failed"})
        except (URLError, TimeoutError, json.JSONDecodeError, KeyError, ValueError, RuntimeError) as error:
            self._json(500, {"error": str(error)})

    def _upload(self, payload):
        filename = payload.get("filename", "")
        encoded = payload.get("data", "")
        if not filename or not isinstance(encoded, str):
            raise ValueError("filename and data are required")
        raw = base64.b64decode(encoded, validate=True)
        if len(raw) > MAX_UPLOAD:
            raise ValueError("File exceeds the 5 MB upload limit")
        text = extract_text(filename, raw)
        chunks = chunk_text(text)
        if not chunks:
            raise ValueError("The document contains no readable text")
        document_id = filename
        DOCUMENTS[document_id] = {"filename": filename, "chars": len(text), "chunks": len(chunks)}
        CHUNKS[:] = [chunk for chunk in CHUNKS if chunk["filename"] != filename]
        CHUNKS.extend({"filename": filename, "chunk": i + 1, "text": chunk}
                      for i, chunk in enumerate(chunks))
        self._json(200, {"filename": filename, "chunks": len(chunks), "documents": len(DOCUMENTS)})

    def _chat(self, payload):
        messages = payload.get("messages")
        if not isinstance(messages, list) or not messages:
            raise ValueError("messages must be a non-empty array")
        if not API_KEY:
            raise RuntimeError("GROQ_API_KEY is not configured")
        groq_payload = json.dumps({
            "model": MODEL,
            "messages": rag_prompt(messages),
            "temperature": 0.7,
            "max_tokens": 2048,
            "stream": False,
        }).encode("utf-8")
        request = Request(
            "https://api.groq.com/openai/v1/chat/completions",
            data=groq_payload,
            headers={
                "Authorization": f"Bearer {API_KEY}",
                "Content-Type": "application/json",
                "User-Agent": "Smart-AI/1.0",
            },
            method="POST",
        )
        with urlopen(request, timeout=60) as response:
            result = json.loads(response.read().decode("utf-8"))
        content = result["choices"][0]["message"]["content"]
        self._json(200, {"content": content, "rag": bool(retrieve(messages[-1]["content"]))})

    def _image(self, payload):
        prompt = str(payload.get("prompt", "")).strip()
        mode = payload.get("mode", "search")
        count = max(1, min(4, int(payload.get("count", 1))))
        history = payload.get("history", [])
        if not prompt:
            prompt = self._resolve_subject(str(payload.get("request", "")), history)
            if not prompt:
                raise ValueError("Could not identify the image subject from the conversation")
        if mode == "generate":
            images = self._generate_images(prompt, count)
        else:
            images = self._search_images(prompt, count)
        self._json(200, {"mode": mode, "images": images})

    def _resolve_subject(self, request, history):
        if not API_KEY:
            raise RuntimeError("GROQ_API_KEY is not configured")
        recent = history[-8:] if isinstance(history, list) else []
        if recent and recent[-1].get("role") == "user":
            recent = recent[:-1]
        messages = [
            {
                "role": "system",
                "content": (
                    "Identify the exact main subject or entity discussed in the latest assistant answer. "
                    "Return only the subject phrase. For a person, return the person's full name. "
                    "For a place or object, return the exact place or object name. "
                    "If the subject cannot be identified, return UNKNOWN."
                ),
            },
            *recent,
        ]
        groq_payload = json.dumps({
            "model": MODEL,
            "messages": messages,
            "temperature": 0,
            "max_tokens": 300,
            "reasoning_effort": "low",
            "stream": False,
        }).encode("utf-8")
        request_obj = Request(
            "https://api.groq.com/openai/v1/chat/completions",
            data=groq_payload,
            headers={
                "Authorization": f"Bearer {API_KEY}",
                "Content-Type": "application/json",
                "User-Agent": "Smart-AI/1.0",
            },
            method="POST",
        )
        with urlopen(request_obj, timeout=60) as response:
            result = json.loads(response.read().decode("utf-8"))
        subject = result["choices"][0]["message"]["content"].strip()
        return "" if subject.upper() == "UNKNOWN" else subject

    def _search_images(self, subject, count):
        params = urlencode({
            "action": "query",
            "generator": "search",
            "gsrsearch": subject,
            "gsrnamespace": 6,
            "gsrlimit": max(10, count * 3),
            "prop": "imageinfo",
            "iiprop": "url|mime",
            "iiurlwidth": 1200,
            "format": "json",
            "origin": "*",
        })
        request = Request(
            f"https://commons.wikimedia.org/w/api.php?{params}",
            headers={"User-Agent": "Smart-AI/1.0"},
        )
        with urlopen(request, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))
        if result.get("error"):
            info = result["error"].get("info") or result["error"].get("code") or "Unknown search error"
            raise RuntimeError(f"Image search API failed: {info}")
        pages = result.get("query", {}).get("pages", {})
        images = []
        for page in pages.values():
            info = (page.get("imageinfo") or [{}])[0]
            mime = info.get("mime", "")
            url = info.get("thumburl") or info.get("url")
            if not url or not mime.startswith("image/"):
                continue
            try:
                with urlopen(Request(url, headers={"User-Agent": "Smart-AI/1.0"}), timeout=30) as image_response:
                    content_type = image_response.headers.get_content_type()
                    raw = image_response.read(MAX_UPLOAD + 1)
                if not content_type.startswith("image/") or len(raw) > MAX_UPLOAD:
                    continue
                title = page.get("title", "Image").replace("File:", "").rsplit(".", 1)[0]
                page_title = page.get("title", "").replace("File:", "")
                source_url = "https://commons.wikimedia.org/wiki/File:" + quote(page_title, safe="")
                images.append({
                    "url": url,
                    "title": title,
                    "source": "Wikimedia Commons",
                    "source_url": source_url,
                    "description": f"Photo search result for “{subject}”",
                })
            except (HTTPError, URLError, TimeoutError):
                continue
            if len(images) == count:
                break
        if not images:
            raise RuntimeError("No relevant images were found. Image search may be unavailable.")
        return images

    def _generate_images(self, subject, count):
        images = []
        failures = []
        for index in range(count):
            seed = 9000 + index
            url = (
                "https://image.pollinations.ai/prompt/"
                + quote(subject, safe="")
                + f"?width=1024&height=1024&nologo=true&seed={seed}"
            )
            try:
                with urlopen(Request(url, headers={"User-Agent": "Smart-AI/1.0"}), timeout=90) as response:
                    content_type = response.headers.get_content_type()
                    raw = response.read(MAX_UPLOAD + 1)
                if not content_type.startswith("image/") or len(raw) > MAX_UPLOAD:
                    continue
                images.append({
                    "url": url,
                    "title": f"AI image: {subject}",
                    "source": "AI image generation",
                    "source_url": url,
                    "description": f"AI-generated visual for “{subject}”",
                })
            except HTTPError as error:
                failures.append(f"HTTP {error.code}: {error.reason}")
                continue
            except (URLError, TimeoutError) as error:
                failures.append(str(error))
                continue
        if not images:
            detail = failures[-1] if failures else "Unknown generation error"
            raise RuntimeError(f"AI image generation API failed: {detail}")
        return images

    def _json(self, status, payload):
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):
        print(f"[server] {format % args}")


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 8000), ChatHandler)
    print("Smart AI running at http://127.0.0.1:8000")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
