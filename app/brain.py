"""Claude sessions: Haiku and Sonnet are kept warm, Opus only on demand for difficult tasks."""
import asyncio, base64, json, os, pathlib, re, tempfile, threading, time, tomllib
from paths import DATA, BUNDLED
import usage_log, connection
from actions import LineStream
from prompts import PROMPT, PROMPT_SONNET, PROMPT_STRONG, PROMPT_LEARN, PROMPT_ASSIST

ALLOWED = {"haiku": "claude-haiku-5-5", "sonnet": "claude-sonnet-5-6", "strong": "claude-opus-5-6"}
WARM = ("haiku", "sonnet")  # "strong" uses the most of the plan: never keep one in reserve
STRONGER = {"haiku": "sonnet", "sonnet": "strong"}
MAX_COUNT = 5


class SettingsError(SystemExit):
    pass


NO_CREDIT = "Your Anthropic account has no credit. You can add some at platform.claude.com under Billing."


class NotSignedIn(Exception):
    pass


DEFAULTS = BUNDLED / "config.toml"  # new settings and words arrive from here with an update


def with_defaults(c, standard):
    """What the user has not set comes from the file shipped with the app. The user's values always win."""
    if not pathlib.Path(standard).exists():
        return c
    with open(standard, "rb") as f:
        s = tomllib.load(f)
    return {t: {**s.get(t, {}), **c.get(t, {})} for t in {**s, **c}}


def settings(path=None):
    """Reads config.toml and refuses to start with models that are not allowed."""
    p = pathlib.Path(path or DATA / "config.toml")
    with open(p, "rb") as f:
        c = tomllib.load(f)
    for name, wanted in ALLOWED.items():
        is_value = c.get("models", {}).get(name, wanted)
        if is_value != wanted:
            raise SettingsError(f"Start refused: config.toml names \"{is_value}\" as the model \"{name}\". Only \"{wanted}\" is allowed.")
    if set(c.get("models", {})) - set(ALLOWED):
        raise SettingsError("Start refused: under [models] only haiku, sonnet and strong are allowed.")
    return with_defaults(c, DEFAULTS)


def change_setting(prefix, name, value, path=None):
    """Changes exactly one line in config.toml. Comments and everything else stay as they are."""
    p = pathlib.Path(path or DATA / "config.toml"); z = p.read_text(encoding="utf-8").splitlines(); fresh = json.dumps(value, ensure_ascii=False)
    a = next((i for i, x in enumerate(z) if re.match(rf"\[{re.escape(prefix)}\]", x)), None)
    if a is None:
        z += ["", f"[{prefix}]"]; a = len(z) - 1
    e = next((i for i in range(a + 1, len(z)) if z[i].startswith("[")), len(z)); pattern = rf"({re.escape(name)}\s*=\s*)(\"[^\"]*\"|[^#\s]+)"
    i = next((i for i in range(a + 1, e) if re.match(pattern, z[i])), None)
    if i is None:
        z.insert(a + 1, f"{name} = {fresh}")
    else:
        z[i] = re.sub(pattern, lambda m: m[1] + fresh, z[i], count=1)
    t = "\n".join(z) + "\n"; tomllib.loads(t); h = p.with_suffix(".new"); h.write_text(t, encoding="utf-8"); os.replace(h, p)


def clean_environment():
    """Do not inherit settings from a surrounding Claude app. The user's own key still applies."""
    for n in list(os.environ):
        if n.startswith(("CLAUDE", "ANTHROPIC")) and n not in ("CLAUDE_CONFIG_DIR", "ANTHROPIC_API_KEY"):
            del os.environ[n]


def without_console():
    """Claude runs as a console program in the background. Without this, Windows opens a black window for it."""
    import anyio
    old = anyio.open_process
    if getattr(old, "without_console", False):
        return

    async def quiet(*a, **k):
        k["creationflags"] = k.get("creationflags", 0) | 0x08000000  # CREATE_NO_WINDOW
        return await old(*a, **k)
    quiet.without_console = True; anyio.open_process = quiet


INSTALLED_PROGRAMS = ""  # set by Starter.load


REPEATABLE = ("BUTTON LIST", "APP PROFILE", "LEARNED BY ITSELF", "OPEN WINDOWS", "WHAT THE USER DID", "SO FAR")


class Session:
    seen = None  # what already stands further up in this conversation: {section: text}, plus "picture"

    def save_tokens(self, text, picture):
        """Do not send unchanged sections or the same picture again, Claude still has them in the same conversation."""
        old = self.seen or {}; fresh = dict(old); parts = text.split("\n\n"); task = next((i for i, x in enumerate(parts) if x.startswith("USER REQUEST:")), len(parts))
        for i, x in enumerate(parts[:task]):
            header = next((s for s in REPEATABLE if x.startswith(s)), None)
            if header and len(x) > 150:
                if old.get(header) == x:
                    parts[i] = f"{header}: unchanged, still as shown above."
                fresh[header] = x
            elif picture and x.startswith("PICTURE:") and old.get("picture") == picture:
                parts[i] = x.rstrip(".") + ". It is exactly the same as the last picture above, use that one."; picture = None
        if picture:
            fresh["picture"] = picture
        self.seen = fresh; return "\n\n".join(parts), picture

    warn = staticmethod(lambda i: None)

    def __init__(self, kind, prompt=None):
        self.prompt = prompt or {"strong": PROMPT_STRONG, "sonnet": PROMPT_SONNET}.get(kind, PROMPT) + (f"\n\nINSTALLED PROGRAMS (choose the right one yourself if the user names none):\n{INSTALLED_PROGRAMS}" if INSTALLED_PROGRAMS else ""); self.kind, self.model = kind, ALLOWED[kind]; self.c = None; self.idle = False; self.tokens = 0; self.used = False; self.dead = False

    async def connect(self):
        from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient
        without_console()
        o = ClaudeAgentOptions(cli_path=connection.claude_path() if connection.USE_INSTALLED else None, model=self.model, tools=[], setting_sources=[], strict_mcp_config=True, skills=[], include_partial_messages=True, system_prompt=self.prompt, effort="medium" if self.kind == "strong" else "low",
                               verbatim_prompts=True, **({"thinking": {"type": "disabled"}} if self.kind == "haiku" else {}),  # "@file" or "/command" in text from the screen stays plain text
                               cwd=tempfile.gettempdir(), extra_args={"no-session-persistence": None})  # nothing goes to the disk
        self.c = ClaudeSDKClient(o); await self.c.connect()
        if self.kind in WARM:
            q = LineStream(); await self.send_request("Only warming up. Answer: done", None, q); self.used = False
            if "authentication" in (q.error or ""):
                raise NotSignedIn
        self.idle = True

    async def send_request(self, text, picture, stream, watch=None):
        """Sends a request and passes on every finished line at once."""
        from claude_agent_sdk import AssistantMessage, RateLimitEvent, ResultMessage, StreamEvent
        self.idle = False; self.used = True; with_picture = bool(picture); text, picture = self.save_tokens(text, picture); content = [{"type": "text", "text": text}]
        if picture:
            content.insert(0, {"type": "image", "source": {"type": "base64", "media_type": picture[1], "data": base64.b64encode(picture[0]).decode()}})

        async def gen():
            yield {"type": "user", "message": {"role": "user", "content": content}, "parent_tool_use_id": None}
        rest = ""; model = None; closed = False; t0 = time.perf_counter(); first = None; limit = ""
        try:
            await self.c.query(gen())
            async for m in self.c.receive_response():
                if isinstance(m, StreamEvent):
                    e = m.event; type_ = e.get("type")
                    if type_ == "message_start":
                        model = e["message"].get("model")
                        if model and not model.startswith(self.model):
                            stream.finish(f"Wrong model: {model}"); closed = True
                    elif type_ == "content_block_delta" and e["delta"].get("type") == "text_delta" and not closed:
                        rest += e["delta"]["text"]
                        while "\n" in rest:
                            z, rest = rest.split("\n", 1)
                            if z.strip():
                                first = first or time.perf_counter(); watch and watch.lap("claude_first_line")
                            stream.line(z)
                    elif type_ == "message_stop" and not closed:  # do not wait for the final event
                        first = first or time.perf_counter(); watch and watch.lap("claude_first_line")
                        stream.line(rest); rest = ""; stream.finish(); closed = True
                elif isinstance(m, RateLimitEvent):
                    i = m.rate_limit_info
                    if i.status == "allowed_warning":
                        self.warn(i)
                    if i.status == "rejected":
                        when = time.strftime(" until %H:%M", time.localtime(i.resets_at)) if i.resets_at else ""
                        limit = f"Your Claude limit is reached{when}. Simple commands still work."
                elif isinstance(m, AssistantMessage) and m.error and not closed:
                    stream.finish(limit or (NO_CREDIT if m.error == "billing_error" else f"Claude reports: {m.error}")); closed = True
                elif isinstance(m, ResultMessage):
                    us = m.usage or {}; fresh = us.get("input_tokens", 0) + us.get("cache_creation_input_tokens", 0); old = us.get("cache_read_input_tokens", 0)
                    self.tokens = fresh + old + us.get("output_tokens", 0)
                    usage_log.write("claude", model=model, new=fresh, cache=old, output=us.get("output_tokens", 0), picture=with_picture, first=first and round(first - t0, 3), full=round(time.perf_counter() - t0, 3))
                    if m.is_error and not closed:
                        stream.finish(limit or f"Claude reports: {(m.result or m.subtype)[:200]}"); closed = True
            self.idle = True
        except Exception as x:
            self.dead = True
            if not closed:
                stream.finish(limit or f"Connection to Claude interrupted: {type(x).__name__}: {str(x)[:200]}"); closed = True
        finally:
            if not closed:
                stream.finish(limit or None)

    async def close(self):
        self.dead = True; self.idle = False
        try:
            await asyncio.wait_for(self.c.disconnect(), 5)
        except Exception:
            pass


class Brain:
    """Runs in its own asyncio loop. Keeps one warm Haiku and one warm Sonnet session ready."""

    def __init__(self, notify=lambda kind, data: None):
        self.notify = notify; self.everything = []; self.opening = dict.fromkeys(ALLOWED, 0); self.no_strong = False; self.error = ""; self.ready = threading.Event(); self.loop = asyncio.new_event_loop(); self.current_session = None; self.ended = False; self.assistant = None; self.assistant_opening = False
        self.warned = set(); Session.warn = staticmethod(self._warn); threading.Thread(target=self._loop, daemon=True, name="Brain").start()

    def _warn(self, i):
        """The plan limit is getting close: say it only once per time window."""
        if i.resets_at not in self.warned:
            self.warned.add(i.resets_at); how = f"{i.utilization:.0%} used" if i.utilization else "almost used up"
            self.notify("limit", f"Your Claude limit is {how}" + (time.strftime(", resets on %b %d at %H:%M.", time.localtime(i.resets_at)) if i.resets_at else "."))

    def stronger(self, kind):
        """One step stronger. Not Opus if the plan limit is close or the plan does not allow it."""
        h = STRONGER.get(kind, kind)
        return kind if h == "strong" and (self.no_strong or any(t and t > time.time() for t in self.warned)) else h

    signed_out = False

    def _loop(self):
        asyncio.set_event_loop(self.loop); self.loop.run_forever()

    def start(self):
        asyncio.run_coroutine_threadsafe(self._refill(), self.loop); asyncio.run_coroutine_threadsafe(self._open_assistant(), self.loop)

    async def _refill(self):
        await asyncio.gather(*(self._new_session(a) for a in WARM if not self.opening[a] and not any(s.kind == a and not s.dead and not s.used for s in self.everything)))
        if all(any(s.kind == a and s.idle for s in self.everything) for a in WARM):
            self.ready.set()

    async def _new_session(self, kind):
        if self.ended or len([s for s in self.everything if not s.dead]) + sum(self.opening.values()) >= MAX_COUNT:
            return None
        self.opening[kind] += 1; s = Session(kind)
        try:
            await asyncio.wait_for(s.connect(), 60); self.error = ""
            if not s.dead:
                self.everything.append(s); return s
            self.error = "No connection to Claude."
        except NotSignedIn:
            self.signed_out = True; await s.close(); return None
        except Exception as x:
            self.error = f"{type(x).__name__}: {str(x)[:200]}"; await s.close()
        finally:
            self.opening[kind] -= 1
        self.notify("brain_error", self.error)
        return None

    def ask(self, kind, text, picture=None, watch=None):
        """Starts a request and returns the line stream at once."""
        q = LineStream(); asyncio.run_coroutine_threadsafe(self._ask(kind, text, picture, q, watch), self.loop); return q

    async def _ask(self, kind, text, picture, q, watch):
        try:
            s = None; end = time.perf_counter() + 30
            while s is None:
                candidates = [x for x in self.everything if x.kind == kind and x.idle and not x.dead and x.tokens < 30_000]
                s = min(candidates, key=lambda x: x.used, default=None)
                if s is None:
                    if not self.opening[kind]:
                        await self._make_room(kind); s = await self._new_session(kind)
                    else:
                        await asyncio.sleep(0.03)
                    if s is None and (time.perf_counter() > end or (self.error and not self.opening[kind])):
                        q.finish(f"Claude is not reachable. {self.error}"); return
            self.current_session = s; await s.send_request(text, picture, q, watch)
        except Exception as x:
            q.finish(f"{type(x).__name__}: {x}")

    async def _make_room(self, kind):
        alive_sessions = [s for s in self.everything if not s.dead]
        if len(alive_sessions) >= MAX_COUNT:
            gone = next((s for s in alive_sessions if s.idle and s.used), None) or next((s for s in alive_sessions if s.idle and s.kind != kind), None)
            if gone:
                await gone.close()
        self.everything = [s for s in self.everything if not s.dead]

    # ----- listening along: a small conversation of its own, so that tasks never wait for it -----
    def complete_until(self, pieces, answer):
        """Asks up to which piece the request can already be carried out. answer(number) comes later, never on errors."""
        s = self.assistant
        if s and not s.dead and not s.idle:
            return False
        asyncio.run_coroutine_threadsafe(self._assist_ask(pieces, answer), self.loop); return True

    async def _open_assistant(self):
        if self.assistant_opening or self.ended:
            return
        self.assistant_opening = True; s = Session("haiku", PROMPT_ASSIST); old = self.assistant
        try:
            await asyncio.wait_for(s.connect(), 60); self.assistant = s
            if old:
                await old.close()
        except Exception:
            await s.close()
        finally:
            self.assistant_opening = False

    async def _assist_ask(self, pieces, answer):
        s = self.assistant
        if not s or s.dead:
            await self._open_assistant(); return
        if not s.idle:
            return
        q = LineStream(); run_loop = asyncio.ensure_future(s.send_request(" ".join(f"{i}) {x}" for i, x in enumerate(pieces, 1)), None, q))
        while not q.closed:  # the number counts, not the final event
            await asyncio.sleep(0.01)
        z = "".join(q.rest()[:1]).strip()
        if z.isdigit() and 0 <= int(z) < len(pieces):
            answer(int(z))
        await run_loop
        if s.tokens > 5000:
            asyncio.ensure_future(self._open_assistant())  # a fresh conversation, so it stays cheap and fast

    def take_note(self, text, answer):
        """Small question for the notebook of learned ways, in a conversation of its own. If something fails, simply nothing comes."""
        async def run():
            s = Session("haiku", PROMPT_LEARN)
            try:
                await asyncio.wait_for(s.connect(), 60); q = LineStream(); await asyncio.wait_for(s.send_request(text, None, q), 30)
                if not q.error:
                    answer(q.rest())
            except Exception:
                pass
            finally:
                await s.close()
        if not self.ended:
            asyncio.run_coroutine_threadsafe(run(), self.loop)

    def cancel(self):
        """Stops the running answer (stop or correction)."""
        s = self.current_session
        if s and s.c and not s.idle and not s.dead:
            s.seen = None  # interrupted: unclear what Claude still has in front of it
            async def go():
                try:
                    await asyncio.wait_for(s.c.interrupt(), 3)
                except Exception:
                    pass
            asyncio.run_coroutine_threadsafe(go(), self.loop)

    def task_done(self):
        """Prepares fresh sessions in the background after every task. The old ones stay until the new ones are ready:
        otherwise somebody who keeps talking would wait about a second each time."""
        async def go():
            old = [s for s in self.everything if s.used and not s.dead]
            if len([s for s in self.everything if not s.dead]) + sum(self.opening.values()) + len(WARM) <= MAX_COUNT:
                await self._refill()
            for s in old:
                for _ in range(100):
                    if s.idle or s.dead:
                        break
                    await asyncio.sleep(0.1)
                await s.close()
            self.everything = [s for s in self.everything if not s.dead]; await self._refill()
        asyncio.run_coroutine_threadsafe(go(), self.loop)

    def end(self):
        self.ended = True

        async def go():
            await asyncio.gather(*(s.close() for s in [*self.everything, *([self.assistant] if self.assistant else [])]), return_exceptions=True)
        try:
            asyncio.run_coroutine_threadsafe(go(), self.loop).result(8)
        except Exception:
            pass
