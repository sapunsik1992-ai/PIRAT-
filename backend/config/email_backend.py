import sys

from django.core.mail.backends.base import BaseEmailBackend


class ReadableConsoleEmailBackend(BaseEmailBackend):
    def __init__(self, fail_silently=False, stream=None):
        super().__init__(fail_silently=fail_silently)
        self.stream = stream or sys.stdout

    def _write(self, text):
        encoding = getattr(self.stream, "encoding", None)
        if encoding:
            text = text.encode(encoding, errors="backslashreplace").decode(encoding)
        self.stream.write(text)

    def send_messages(self, email_messages):
        sent_count = 0
        for message in email_messages:
            self._write("----- Email -----\n")
            self._write(f"Subject: {message.subject}\n")
            self._write(f"To: {', '.join(message.to)}\n")
            self._write(f"{message.body}\n")
            self.stream.flush()
            sent_count += 1
        return sent_count
