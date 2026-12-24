"""Split streamed model output into safe text and quote proposals.

Text is released as it arrives, except while it could be the start of a
<cite> tag or is inside quotation marks. Those parts are held until they are
complete, so unchecked quotations never reach the screen looking genuine.
"""

import re

_OPEN = re.compile(r'<cite\s+doc="?([A-Za-z0-9]+)"?\s*>')
_CLOSE = "</cite>"
_QUOTE_MARKS = {'"': '"', "\u201c": "\u201d"}
MAX_HELD = 600


class AnswerParser:
    def __init__(self):
        self.buffer = ""

    def feed(self, delta: str) -> list[tuple]:
        self.buffer += delta
        return self._drain(final=False)

    def finish(self) -> list[tuple]:
        return self._drain(final=True)

    def _drain(self, final: bool) -> list[tuple]:
        """Events: ("text", s) | ("cite", doc_key, quote) | ("inline", open, s, close)."""
        events: list[tuple] = []

        def text(value: str) -> None:
            if value:
                events.append(("text", value))

        while self.buffer:
            starts = [i for i in (self.buffer.find(c) for c in ["<", *_QUOTE_MARKS]) if i != -1]
            if not starts:
                text(self.buffer)
                self.buffer = ""
                break
            position = min(starts)
            text(self.buffer[:position])
            self.buffer = self.buffer[position:]
            mark = self.buffer[0]

            if mark in _QUOTE_MARKS:
                end = self.buffer.find(_QUOTE_MARKS[mark], 1)
                newline = self.buffer.find("\n")
                if end != -1 and (newline == -1 or end < newline):
                    events.append(("inline", mark, self.buffer[1:end], _QUOTE_MARKS[mark]))
                    self.buffer = self.buffer[end + 1 :]
                elif newline != -1 or len(self.buffer) > MAX_HELD or final:
                    text(mark)  # an unpaired mark is just punctuation
                    self.buffer = self.buffer[1:]
                else:
                    break
                continue

            opening = _OPEN.match(self.buffer)
            if opening:
                end = self.buffer.find(_CLOSE, opening.end())
                if end != -1:
                    events.append(("cite", opening.group(1), self.buffer[opening.end() : end].strip().strip('"\u201c\u201d')))
                    self.buffer = self.buffer[end + len(_CLOSE) :]
                elif final:
                    self.buffer = ""  # a cut-off quote is dropped, never shown
                else:
                    break
                continue
            could_be_tag = "<cite".startswith(self.buffer[:5]) and ">" not in self.buffer
            if could_be_tag and len(self.buffer) < 60:
                if final:
                    self.buffer = ""
                break
            text("<")
            self.buffer = self.buffer[1:]
        return events
